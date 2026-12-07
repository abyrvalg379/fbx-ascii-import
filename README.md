# GEO/FBX Auto Import

![GEO/FBX Auto Import](cover.png)

Blender addon for importing **ASCII FBX** (the format Houdini exports by default) and **Houdini geometry** files (`.geo`, `.bgeo`, `.bgeo.sc`), with automatic format detection.

*Документация на русском: [README.ru.md](README.ru.md)*

## The problem

Houdini's FBX export ships in ASCII format by default — and Blender's built-in importer rejects it with *"ASCII FBX files are not supported"*. The usual workaround is an extra conversion step (Autodesk FBX Converter, re-export). This addon reads ASCII FBX directly in Blender. Houdini's binary `.bgeo` and packed `.bgeo.sc` files are parsed natively as well — no Houdini install required.

## Features

**Auto format detection** — just drop the file, no guessing:

| Detected format | Import |
|---|---|
| Houdini BGEO (binary, `.bgeo`) | built-in parser (NSJb token stream) |
| Houdini packed BGEO (`.bgeo.sc`) | built-in parser (blosc2 + NSJb, via bundled libblosc2.dll) |
| Houdini GEO (`.geo`): modern JSON and legacy PGEOMETRY | built-in parser |
| gzip-wrapped geometry (`.geo.gz`, `.bgeo.gz`) | decompressed automatically |
| FBX ASCII (Houdini, 3ds Max) | built-in parser |
| FBX binary | delegated to Blender's built-in importer |

**FBX ASCII:** meshes with normals and UVs, multi-materials (→ Principled BSDF), lights (Point / Sun / Spot / Area), cameras.

**Houdini geometry:** vertices, polygons (closed & open), curves as edges, PolySoup primitives, normals (point & corner scope), UVs (point & corner scope), vertex colors (Cd), detail attributes, point groups (→ vertex groups) and primitive groups (→ material slots). Large meshes (millions of polygons) are built via a fast direct-to-buffer path.

**Drag-and-drop:** drop a `.fbx`, `.geo` or `.bgeo` file into the 3D Viewport — the format is detected from file content. Binary FBX keeps working: it is passed to the built-in importer.

## Installation

Requires Blender 4.2+

1. Download `fbx_ascii_import.zip` from the [latest release](https://github.com/abyrvalg379/fbx-ascii-import/releases/latest)
2. Blender → Edit → Preferences → Add-ons → Install…
3. Enable **Import-Export: GEO/FBX Auto Import**

## Usage

- **File → Import → GEO/FBX Auto (.fbx .geo .bgeo)**
- or drag-and-drop into the 3D Viewport

## Limitations

- No bones / skin deformers / animation — meshes, lights and cameras only
- ASCII dialects tested: Houdini 20.x, 3ds Max
- Geometry tested: Houdini 20.0 / 20.5 (`.bgeo` NSJb, packed `.bgeo.sc`, modern `.geo`)
- Volumes and packed-disk primitives are not imported; geometry containers other than `scf1` inside `.bgeo.sc` are not supported
- Windows only for `.bgeo.sc` (the bundled `libblosc2.dll`; `.geo` / `.bgeo` work everywhere)

## License

GPL-2.0-or-later — see [LICENSE](LICENSE).

Author: **Maksim Kovalev**
