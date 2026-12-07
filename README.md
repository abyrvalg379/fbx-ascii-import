# GEO/FBX Auto Import

![GEO/FBX Auto Import](cover.png)

Blender addon for importing **Houdini geometry** — `.bgeo`, packed `.bgeo.sc`, `.geo` — and **ASCII FBX**, with automatic format detection. No Houdini install required.

*Документация на русском: [README.ru.md](README.ru.md)*

## The problem

Houdini caches and transfers everything as BGEO — sims, USD workflows, asset pulls from other departments — and Blender can't read any of it. And even in 2026, Houdini's FBX export still ships in ASCII by default, which Blender's built-in importer rejects with *"ASCII FBX files are not supported"*. The usual workaround is a chain of conversions (re-export from Houdini, Autodesk FBX Converter…). This addon reads all of these formats directly, as they are.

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

**Houdini geometry:** vertices, polygons (closed & open), curves as edges, PolySoup primitives, normals (point & corner scope), UVs (point & corner scope), vertex colors (Cd), detail attributes, point groups (→ vertex groups) and primitive groups (→ material slots). Large meshes (millions of polygons) are built via a fast direct-to-buffer path.

**FBX ASCII:** meshes with normals and UVs, multi-materials (→ Principled BSDF), lights (Point / Sun / Spot / Area), cameras.

**Drag-and-drop:** drop any supported file into the 3D Viewport — the format is detected from file content. Binary FBX keeps working: it is passed to the built-in importer.

## Installation

Requires Blender 4.2+ (`.bgeo.sc` decoding is Windows-only — it uses the bundled `libblosc2.dll`; the other formats work everywhere)

1. Download `fbx_ascii_import.zip` from the [latest release](https://github.com/abyrvalg379/geo-fbx-auto-import/releases/latest)
2. Blender → Edit → Preferences → Add-ons → Install…
3. Enable **Import-Export: GEO/FBX Auto Import**

## Usage

- **File → Import → GEO/FBX Auto (.fbx .geo .bgeo .bgeo.sc)**
- or drag-and-drop into the 3D Viewport

## Limitations

- No bones / skin deformers / animation — meshes, lights and cameras only
- Formats tested with Houdini 20.0 and 20.5 output; 3ds Max ASCII FBX
- Volumes and packed-disk primitives are not imported; geometry containers other than `scf1` inside `.bgeo.sc` are not supported

## License

GPL-2.0-or-later — see [LICENSE](LICENSE).

Author: **Maksim Kovalev**
