# NOTICE

GEO/FBX Auto Import — Blender addon for importing Houdini GEO/BGEO and ASCII FBX files
Copyright (C) 2026 Maksim Kovalev <m.kovalev089@gmail.com>

This project is licensed under the GNU General Public License v3.0 or later - see the LICENSE file for the verbatim license text.

The NSJb binary geometry reader (`bgeo_parser.py`) was written from an
independent empirical study of files produced by Houdini 20.5 (SideFX); it
contains no Houdini SDK or HDK code.

This addon bundles `libblosc2.dll` (c-blosc2, BSD 3-Clause, (c) The Blosc
Developers) to decode the blosc2-compressed chunks inside `.bgeo.sc` files.
See LICENSE-libblosc2.txt.
