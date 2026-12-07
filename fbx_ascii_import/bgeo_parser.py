# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (c) 2026 Maksim Kovalev
"""Houdini modern geometry parser: NSJb binary (.bgeo) + JSON ASCII (.geo).

Houdini 12.5+ saves geometry in the NSJ ("New Serialisation JSON") container:
  .bgeo    -> binary token stream, magic b"\\x7fNSJb"
  .geo     -> the same grammar as plain JSON text
  .bgeo.sc -> SCF container (b"scf1"): blosc2-compressed chunks of the NSJb
              stream; decoded via the bundled libblosc2.dll through ctypes
  *.gz     -> gzip wrapper around any of the above

Token codes (verified against Houdini 20.5 output):
  0x5B/0x5D  array begin/end, 0x7B/0x7D dict begin/end
  0x30/0x31  false/true
  0x2B <idx:w> <len:w> <bytes>   intern string; the occurrence itself always
                                 follows immediately as a 0x26 back-reference
  0x26 <idx:w>                   string back-reference (emits the value)
  0x27 <len:w> <bytes>           literal string
  0x10 <i32> bool, 0x11 i8, 0x12 i16, 0x13 i32, 0x14 i64
  0x19 f32, 0x1A f64
  0x40 <elem> <count:w> <data>   typed array
  width <w>: byte < 0xF0 -> value itself; 0xF0 -> literal 240 (verified);
             0xFn -> n-byte little-endian value (F2 u16 and F4 u32 verified)
"""

import ctypes
import gzip
import json
import os
import struct

from .geo_parser import GEOGeometry

MAGIC_NSJB = b'\x7fNSJb'
MAGIC_GZIP = b'\x1f\x8b'

# typed-array element codes: code -> (struct char, item size)
# 0x10 (bool) is not here: it is bit-packed, see read_value()
_ELEM = {
    0x11: ('b', 1),
    0x12: ('h', 2),
    0x13: ('i', 4),
    0x14: ('q', 8),
    0x18: ('B', 1),
    0x19: ('f', 4),
    0x1A: ('d', 8),
}

# Primitive run type aliases: short NSJb name -> long ASCII name
_PRIM_TYPE_ALIAS = {
    'p_r': 'Polygon_run',
    'c_r': 'PolygonCurve_run',
}

# Primitive run section key aliases (binary short -> ASCII long)
_PRIM_KEY_ALIAS = {
    's_v': 'startvertex',
    'n_p': 'nprimitives',
    'r_v': 'nvertices_rle',
    'n_v': 'nvertices',
}

_POLY_RUN_TYPES = {'Polygon_run', 'PolygonCurve_run'}


# ─────────────────────────────────────────────────────────────────────
#  Binary token reader (NSJb)
# ─────────────────────────────────────────────────────────────────────

class _NSJBReader:
    """Reads an NSJb token stream into plain Python lists/dicts/scalars."""

    def __init__(self, data: bytes):
        if not data.startswith(MAGIC_NSJB):
            raise ValueError("Not an NSJb stream (bad magic)")
        self._d = data
        self._p = 5
        self._strings = []

    def _u8(self) -> int:
        v = self._d[self._p]
        self._p += 1
        return v

    def _unpack(self, fmt: str):
        v = struct.unpack_from(fmt, self._d, self._p)[0]
        self._p += struct.calcsize(fmt)
        return v

    def _width_value(self) -> int:
        """Read a width-prefixed integer (string index/length, array count).
        0xFn -> n-byte little-endian value follows (F2/F4 verified); 0xF0 is
        the literal 240 (verified: string table index 240 written as f0)."""
        b = self._u8()
        if b < 0xF0:
            return b
        if b == 0xF0:
            return 240
        n = b & 0x0F
        if not 1 <= n <= 8:
            raise ValueError(f"Bad width prefix 0x{b:02x} at {self._p - 1:#x}")
        v = int.from_bytes(self._d[self._p:self._p + n], 'little')
        self._p += n
        return v

    def read_value(self):
        b = self._u8()

        if b == 0x5B:  # '[' array
            items = []
            while self._u8() != 0x5D:  # ']'
                self._p -= 1
                items.append(self.read_value())
            return items

        if b == 0x7B:  # '{' dict (flat key/value pairs)
            items = []
            while self._u8() != 0x7D:  # '}'
                self._p -= 1
                items.append(self.read_value())
            return items

        if b == 0x26:  # '&' string back-reference
            idx = self._width_value()
            if idx >= len(self._strings):
                raise ValueError(f"Bad string back-reference {idx} at {self._p - 1:#x}")
            return self._strings[idx]

        if b == 0x2B:  # '+' intern string + its own occurrence as backref
            idx = self._width_value()
            n = self._width_value()
            s = self._d[self._p:self._p + n].decode('utf-8', 'replace')
            self._p += n
            if idx != len(self._strings):
                raise ValueError(
                    f"String table index {idx} != {len(self._strings)} at {self._p:#x}")
            self._strings.append(s)
            nb = self._u8()
            if nb != 0x26 or self._width_value() != idx:
                raise ValueError(f"Interned string {idx} not followed by back-reference")
            return s

        if b == 0x27:  # "'" literal string
            n = self._width_value()
            s = self._d[self._p:self._p + n].decode('utf-8', 'replace')
            self._p += n
            return s

        if b == 0x30:
            return False
        if b == 0x31:
            return True

        if b == 0x10:
            return bool(self._unpack('<i'))
        if b in (0x11, 0x12, 0x13, 0x14):
            fmt = {0x11: '<b', 0x12: '<h', 0x13: '<i', 0x14: '<q'}[b]
            return self._unpack(fmt)
        if b == 0x19:
            return self._unpack('<f')
        if b == 0x1A:
            return self._unpack('<d')

        if b == 0x40:  # '@' typed array
            elem = self._u8()
            count = self._width_value()
            if elem == 0x10:
                # bool array: bit-packed, padded to 32-bit words
                # (verified: constantpageflags i8-looking runs of ff/00)
                need = ((count + 31) // 32) * 4
                data = self._d[self._p:self._p + need]
                if len(data) < need:
                    raise ValueError(f"Truncated array at {self._p:#x}")
                self._p += need
                out = []
                for i in range(count):
                    out.append(bool((data[i >> 3] >> (i & 7)) & 1))
                return out
            sc = _ELEM.get(elem)
            if sc is None:
                raise ValueError(f"Unknown array element type 0x{elem:02x} at {self._p - 1:#x}")
            need = count * sc[1]
            data = self._d[self._p:self._p + need]
            if len(data) < need:
                raise ValueError(f"Truncated array at {self._p:#x}")
            self._p += need
            return list(struct.unpack(f'<{count}{sc[0]}', data))

        raise ValueError(f"Unknown token 0x{b:02x} at {self._p - 1:#x}")


# ─────────────────────────────────────────────────────────────────────
#  Tree -> GEOGeometry
# ─────────────────────────────────────────────────────────────────────

def _pairs_to_dict(items: list) -> dict:
    """['k1', v1, 'k2', v2, ...] -> {'k1': v1, ...}"""
    return {items[i]: items[i + 1] for i in range(0, len(items) - 1, 2)}


def _flatten_tuples(values) -> list:
    """Normalize attribute values to a flat list (ASCII nests tuples)."""
    if values and isinstance(values[0], list):
        flat = []
        for tup in values:
            flat.extend(tup)
        return flat
    return list(values)


def _rle_decode_bools(pairs: list) -> list:
    mask = []
    for i in range(0, len(pairs) - 1, 2):
        mask.extend([bool(pairs[i + 1])] * int(pairs[i]))
    return mask


def _mask_to_indices(mask) -> list:
    return [i for i, on in enumerate(mask) if on]


class NSJTreeParser:
    """Interprets a parsed NSJ tree (binary or ASCII) into GEOGeometry."""

    def __init__(self, tree: list):
        self.tree = tree
        self.skipped_prims = 0
        self.geo = GEOGeometry()
        self._indices = []
        self._loop_slots = []  # per output loop: global vertex-table slot
        self._face_prim_ids = []  # per output face: original prim index

    # ── attributes ──────────────────────────────────────────────

    def _read_attrib(self, attr) -> dict:
        """[def_pairs, data_pairs] -> {'name', 'scope', 'size', 'values', ...}"""
        d = _pairs_to_dict(attr[0])
        v = _pairs_to_dict(attr[1])
        info = {
            'name': d.get('name'),
            'scope': d.get('scope', 'public'),
            'size': int(v.get('size', 1)),
            'storage': v.get('storage', ''),
        }
        values_dict = v.get('values')
        if isinstance(values_dict, list):
            vd = _pairs_to_dict(values_dict)
            if 'tuples' in vd:
                info['values'] = _flatten_tuples(vd['tuples'])
            elif 'arrays' in vd:
                info['values'] = _flatten_tuples(vd['arrays'])
            elif 'strings' in vd and 'indices' in vd:
                strings = vd['strings']
                info['values'] = [
                    strings[int(i)] if 0 <= int(i) < len(strings) else ''
                    for i in vd['indices']
                ]
                info['is_string'] = True
            elif 'rawpagedata' in vd:
                info['values'] = list(vd['rawpagedata'])
        return info

    def _apply_point_attrib(self, info: dict):
        name, size = info['name'], info['size']
        values = info.get('values')
        if values is None or info.get('is_string'):
            return
        if name == 'P' and size == 3:
            # Houdini Y-up -> Blender Z-up
            self.geo.vertices = [
                (values[i], -values[i + 2], values[i + 1])
                for i in range(0, len(values) - 2, 3)
            ]
        elif name == 'N' and size == 3:
            self.geo.point_normals = [
                (values[i], -values[i + 2], values[i + 1])
                for i in range(0, len(values) - 2, 3)
            ]
        elif name == 'Cd' and size == 3:
            self.geo.point_colors = [
                (values[i], values[i + 1], values[i + 2])
                for i in range(0, len(values) - 2, 3)
            ]
        elif name == 'uv' and size >= 2:
            self.geo.point_uvs = [
                (values[i], values[i + 1])
                for i in range(0, len(values) - 1, size)
            ]

    def _apply_vertex_attrib(self, info: dict):
        """Vertex (corner) attributes: expand to per-loop lists for the built faces."""
        name, size = info['name'], info['size']
        values = info.get('values')
        if values is None or info.get('is_string'):
            return
        slots = self._loop_slots
        if name == 'uv' and size >= 2:
            self.geo.loop_uvs = [
                (values[s * size], values[s * size + 1]) for s in slots]
        elif name == 'N' and size == 3:
            self.geo.loop_normals = [
                (values[s * 3], -values[s * 3 + 2], values[s * 3 + 1])
                for s in slots]

    def _apply_global_attrib(self, info: dict):
        values = info.get('values')
        if values is None or info.get('is_string'):
            return
        if isinstance(values, list) and values:
            self.geo.detail_attributes[info['name']] = (
                values[0] if len(values) == 1 else values)

    # ── primitives ──────────────────────────────────────────────

    def _expand_poly_run(self, rtype: str, rd: dict, prim_id: int,
                         faces: list, open_flags: list, edges: list,
                         face_prim_ids: list):
        """Expand one Polygon_run / PolygonCurve_run entry."""
        idx = self._indices
        start = int(rd.get('startvertex', 0))
        if 'nvertices_rle' in rd:
            rle = rd['nvertices_rle']
            counts = []
            for i in range(0, len(rle) - 1, 2):
                counts.extend([int(rle[i])] * int(rle[i + 1]))
        elif 'nvertices' in rd:
            counts = [int(n) for n in rd['nvertices']]
        else:
            counts = []

        vpos = start
        for nverts in counts:
            if nverts >= 3:
                faces.append(tuple(idx[vpos:vpos + nverts]))
                open_flags.append(rtype == 'PolygonCurve_run')
                self._loop_slots.extend(range(vpos, vpos + nverts))
                face_prim_ids.append(prim_id)
            elif nverts == 2:
                edges.append((idx[vpos], idx[vpos + 1]))
            vpos += nverts

    def _expand_polysoup(self, vertex_map: list, polyinfo: list, prim_id: int,
                         slot_offset: int, faces: list, open_flags: list,
                         edges: list, face_prim_ids: list):
        """Expand one PolySoup primitive.

        polyinfo = [nverts_rle_values, run_counts, corner_vertex_slots]:
        parallel RLE lists (nverts[i] repeated counts[i] times) followed by
        the flat corner list. Corners are global vertex-table slots; the
        soup's vertex map (indexed by slot minus this soup's slot offset)
        yields another vertex-table slot whose pointref entry is the point:
        point = pointref_indices[vertex_map[corner - slot_offset]]."""
        nverts, counts, corners = polyinfo[0], polyinfo[1], polyinfo[2]
        idx = self._indices
        ci = 0
        for k in range(min(len(nverts), len(counts))):
            nv, cnt = int(nverts[k]), int(counts[k])
            for _ in range(cnt):
                slots = corners[ci:ci + nv]
                ci += nv
                if nv >= 3:
                    faces.append(tuple(
                        idx[vertex_map[c - slot_offset]] for c in slots))
                    open_flags.append(False)
                    self._loop_slots.extend(slots)
                    face_prim_ids.append(prim_id)
                elif nv == 2:
                    edges.append((
                        idx[vertex_map[slots[0] - slot_offset]],
                        idx[vertex_map[slots[1] - slot_offset]]))

    def _iter_faces(self, runs: list):
        """Expand primitive runs into faces. Handles Polygon runs, 2-vertex
        curves (as edges) and PolySoup prims. Also records, per output loop,
        the global vertex-table slot so vertex (corner) attributes can be
        expanded to loops later."""
        faces = []
        open_flags = []
        edges = []
        face_prim_ids = []  # original prim index per output face
        prim_id = 0

        for run in runs:
            rd0 = _pairs_to_dict(run[0])
            rtype = rd0.get('type', '')
            rtype = _PRIM_TYPE_ALIAS.get(rtype, rtype)

            if rtype == 'run' and rd0.get('runtype') == 'PolySoup':
                # 20.0+ style: run of PolySoup prims, each [vertex_map, polyinfo]
                offset = 0
                for part in run[1]:
                    self._expand_polysoup(
                        part[0], part[1], prim_id, offset,
                        faces, open_flags, edges, face_prim_ids)
                    offset += len(part[0])
                    prim_id += 1
                continue

            if rtype == 'run':
                # other packed run types (AlembicRef, PackedDisk, ...) carry
                # no inline polygon geometry
                self.skipped_prims += len(run[1])
                prim_id += len(run[1])
                continue

            if rtype == 'PolySoup':
                # 20.5 style: single soup stored as key/value pairs
                rd = _pairs_to_dict(run[1])
                self._expand_polysoup(
                    rd['vertex'], rd['polyinfo'], prim_id, 0,
                    faces, open_flags, edges, face_prim_ids)
                prim_id += 1
                continue

            rd = {_PRIM_KEY_ALIAS.get(k, k): v
                  for k, v in _pairs_to_dict(run[1]).items()}
            if rtype not in _POLY_RUN_TYPES:
                n = len(rd.get('nvertices', [])) if 'nvertices' in rd else sum(
                    int(rd['nvertices_rle'][i + 1])
                    for i in range(0, len(rd.get('nvertices_rle', [])) - 1, 2))
                self.skipped_prims += n
                prim_id += n
                continue

            self._expand_poly_run(
                rtype, rd, prim_id, faces, open_flags, edges, face_prim_ids)
            prim_id += sum(
                int(rd['nvertices_rle'][i + 1])
                for i in range(0, len(rd.get('nvertices_rle', [])) - 1, 2)
            ) if 'nvertices_rle' in rd else len(rd.get('nvertices', []))

        self.geo.edges = edges
        self._face_prim_ids = face_prim_ids
        return faces, open_flags

        self.geo.edges = edges
        return faces, open_flags

    # ── main walk ───────────────────────────────────────────────

    def parse(self) -> GEOGeometry:
        geo = self.geo
        top = self.tree
        if not isinstance(top, list):
            raise ValueError("Unexpected NSJ root (expected a list)")

        # pass 1: topology, primitives, groups
        for i in range(0, len(top) - 1, 2):
            key, value = top[i], top[i + 1]

            if key == 'topology':
                vd = _pairs_to_dict(value)
                pr = _pairs_to_dict(vd.get('pointref', []))
                self._indices = [int(v) for v in pr.get('indices', [])]

            elif key == 'primitives':
                faces, open_flags = self._iter_faces(value)
                geo.faces = faces
                geo.open_faces = open_flags

            elif key in ('pointgroups', 'primitivegroups'):
                for group in value:
                    if not isinstance(group, list) or len(group) < 2:
                        continue
                    gname = _pairs_to_dict(group[0]).get('name')
                    sel = _pairs_to_dict(group[1]).get('selection')
                    if not gname or not isinstance(sel, list) or len(sel) < 2:
                        continue
                    if sel[0] != 'unordered':
                        continue
                    payload = sel[1]
                    if not isinstance(payload, list) or len(payload) < 2:
                        continue
                    enc, data = payload[0], payload[1]
                    if enc == 'boolRLE':
                        data = _rle_decode_bools(data)
                    elif enc in ('i8', 'i16', 'i32', 'i64', 'u8', 'u16', 'u32', 'u64'):
                        data = [bool(v) for v in data]
                    else:
                        continue
                    indices = _mask_to_indices(data)
                    if indices:
                        geo.groups[gname] = {
                            'type': 'point' if key == 'pointgroups' else 'primitive',
                            'indices': indices,
                        }

        # pass 2: attributes (vertex attribs need the faces from pass 1)
        for i in range(0, len(top) - 1, 2):
            if top[i] != 'attributes':
                continue
            ad = _pairs_to_dict(top[i + 1])
            for section, apply_fn in (
                ('pointattributes', self._apply_point_attrib),
                ('vertexattributes', self._apply_vertex_attrib),
                ('globalattributes', self._apply_global_attrib),
            ):
                for attr in ad.get(section, []) or []:
                    try:
                        info = self._read_attrib(attr)
                        apply_fn(info)
                    except (IndexError, TypeError, ValueError):
                        continue

        geo.skipped_prims = self.skipped_prims
        geo.face_prim_ids = self._face_prim_ids
        return geo


# ─────────────────────────────────────────────────────────────────────
#  Public API
# ─────────────────────────────────────────────────────────────────────

def sniff(data: bytes) -> str:
    """Classify raw file bytes."""
    if data.startswith(MAGIC_NSJB):
        return 'nsjb'
    if data.startswith(MAGIC_GZIP):
        return 'gzip'
    if data.startswith(b'scf1'):
        return 'bgeo.sc'
    if data.startswith(b'PGEOMETRY'):
        return 'legacy_geo'
    head = data.lstrip(b'\xef\xbb\xbf \t\r\n')[:32]
    if head.startswith(b'[') or head.startswith(b'{'):
        return 'nsj_ascii'
    return 'unknown'


def load_stream(filepath: str) -> bytes:
    """Read a file, transparently decompressing gzip."""
    with open(filepath, 'rb') as f:
        data = f.read()
    if data.startswith(MAGIC_GZIP):
        data = gzip.decompress(data)
    return data


# ─────────────────────────────────────────────────────────────────────
#  SCF ("Seekable Compressed Format") — packed .bgeo.sc container
# ─────────────────────────────────────────────────────────────────────

def _load_libblosc2():
    """Load the bundled c-blosc2 library via ctypes."""
    dll_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            'libblosc2.dll')
    lib = ctypes.CDLL(dll_path)
    lib.blosc2_decompress.restype = ctypes.c_int
    lib.blosc2_decompress.argtypes = [
        ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t]
    return lib


def read_scf1(data: bytes) -> bytes:
    """Decode an SCF container: 'scf1' + 8 zero bytes, then a sequence of
    blosc2 chunks whose concatenation is the NSJb stream, then a footer."""
    try:
        lib = _load_libblosc2()
    except OSError as e:
        raise ValueError(
            f"Cannot load libblosc2.dll (needed for .bgeo.sc): {e}")

    out = bytearray()
    pos = 12
    n = len(data)
    while pos + 32 <= n:
        if data[pos] != 2:  # blosc chunk format version, footer follows
            break
        cbytes = struct.unpack_from('<i', data, pos + 12)[0]
        nbytes = struct.unpack_from('<i', data, pos + 4)[0]
        if not (32 <= cbytes <= n - pos) or nbytes <= 0:
            break
        src = ctypes.create_string_buffer(bytes(data[pos:pos + cbytes]), cbytes)
        dest = ctypes.create_string_buffer(nbytes)
        r = lib.blosc2_decompress(src, cbytes, dest, nbytes)
        if r < 0:
            break
        out += dest.raw[:nbytes]
        pos += cbytes

    if not out:
        raise ValueError("SCF container holds no decodable blosc2 chunks")
    return bytes(out)


def parse_bgeo(filepath: str) -> GEOGeometry:
    """Parse a modern Houdini geometry file (.bgeo, .geo, .bgeo.sc, .gz)."""
    data = load_stream(filepath)
    kind = sniff(data)

    if kind == 'nsjb':
        tree = _NSJBReader(data).read_value()
    elif kind == 'nsj_ascii':
        tree = json.loads(data.decode('utf-8-sig', 'replace'))
    elif kind == 'bgeo.sc':
        data = read_scf1(data)
        tree = _NSJBReader(data).read_value()
    elif kind == 'legacy_geo':
        raise ValueError("Legacy PGEOMETRY file — use the GEO parser path")
    else:
        raise ValueError(f"Unrecognized geometry container: {kind}")

    if not isinstance(tree, list):
        raise ValueError("Unexpected NSJ document root")

    return NSJTreeParser(tree).parse()
