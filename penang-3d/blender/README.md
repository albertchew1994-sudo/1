# Penang Town Hall and City Hall in Blender, at map scale

Both halls on the Padang in George Town, Penang, modelled in Blender with Python. They stand in their real positions, with the streets, the Padang, the trees and the neighbouring blocks around them. The phone walk-through is in [`../walk/`](../walk/).

![City Hall from the Padang](renders/cityhall.jpg)

| | |
|---|---|
| ![Aerial view](renders/aerial.jpg) | ![Town Hall portico](renders/townhall.jpg) |

## What is measured and what is not

| | Source | How sure |
|---|---|---|
| Ground plans, positions, orientation | OpenStreetMap outlines (via Overture Maps) | about ±1 m |
| City Hall front 61.3 m; Town Hall front 44.9 m, depth 46.7 m | measured on those outlines | about ±1 m |
| Streets, the Padang, tree positions, neighbouring footprints | same map data | about ±1–2 m |
| Heights (eaves about 16 m), roofs, every window and moulding | read from two drone photos, then scaled with the plan | estimates, roughly ±15% |
| City Hall porch, Town Hall portico, both rear elevations | photos plus best guesses | design guesses |
| Neighbouring buildings | plain blocks at the mapped height, else floors × 3.8 m, else 9.1 m | rough |
| Interiors | not modelled | would need floor plans, interior photos or a scan |

The renders and the walk-through are an artist's impression, not a survey.

## Files

| File | What it is |
|---|---|
| `penang_halls.blend` | the Blender scene: two hall collections, the surroundings, a sun and three cameras |
| `build_halls.py` | builds the whole scene from code, saves the .blend, exports the GLB and the walking mask, and renders |
| `site.json` | positions, plans and surroundings in metres (X east, Y north, origin at City Hall's centre) |
| `fit_footprints.py` | turns the map data into `site.json` |
| `query_overture.py` | downloads that map data from Overture Maps' public bucket |
| `renders/` | Cycles renders (64 samples) and the build report |
| `fonts/Cinzel-SemiBold.ttf` | lettering for "TOWN HALL" (SIL Open Font License, from Google Fonts) |

## Rebuild

Needs Python 3.13 with `bpy` 5.3, `shapely`, `pyarrow` and `pillow`.

```bash
python query_overture.py data/                    # map data, about a minute
python fit_footprints.py data/                    # writes site.json
python build_halls.py --out out --render --samples 64
npx gltfpack -i out/penang_halls.glb -o ../walk/penang_halls.glb -kn   # 6.6 MB -> 3.7 MB, no decoder needed
cp out/collision.png out/collision.json ../walk/
```

`collision.png` is a top-down mask at 0.25 m a pixel: white wherever a wall, column, tree trunk or water stands between knee and head height. The walk-through stops you there.

## Credits

Map data © OpenStreetMap contributors, under the Open Database License, via Overture Maps Foundation release 2026-12-16.0 (buildings, base and transportation themes).
