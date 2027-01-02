# x3d.cesium: X3D on the globe

The CesiumJS member of the X3D render family, beside `x3d.threejs` and `x3d.webgpu`. It turns one X3D file (or a glb from
x3d-blender-io) into streamed 3D Tiles 1.1 in which every part still answers to its X3D name, and gives CesiumJS a small
runtime that speaks in those names.

```
npm ci && pip install -r requirements.txt
export X3D_MCP=../../x3d_mcp                       # the X3D reader and tessellator
python3 scenes/make_quarter.py out/quarter.x3d     # an invented town: 11,017 parts in 1.3 MB
python3 -m x3dcesium build out/quarter.x3d out/quarter --at 37.2284 -80.4234 592.4 --datum WGS84-ellipsoid
npm run view                                       # http://localhost:8080/web/viewer.html
```

## What is new here, and what is not

| already in the project, and used or left alone | new here |
|---|---|
| `x3d.geo/cesium-leg`: one glb, one tile, the ENU frame held to CesiumJS | a tile tree with measured error; instancing; identity at every level |
| `x3d_mcp` `ifc_features_glb`, `geo_place_x3d`, `tileset_inspect` | any DEF, not only IFC products; USE told apart |
| x3d.demo geo-bim v1 to v4, cesium-twin, geotiling | a reusable runtime instead of a page each time |
| `tools/tiles3d` (3D Tiles to X3D) | the other direction |

## The contract of this render family

**A part is `(defPath, def, occurrence)`.** `defPath` is the chain of DEF names above it, `occurrence` tells two uses of one DEF
apart. It is in every tile, at every level of detail, so a highlight set from far away is still right after the viewer swaps a
coarse tile for a fine one. Occurrences are numbered in document order: insert a USE in the middle and later ones shift.

| module | does |
|---|---|
| `x3dcesium/scene.py` | two doors into one neutral scene: `.x3d` (DEF, USE, Inline, PROTO, Switch, LOD, GeoLocation, metadata, TouchSensor, Anchor, Viewpoint) and `.glb`. What does not cross is counted in `dropped`, never silent |
| `x3dcesium/tiler.py`, `lod.py` | splits by drawing cost; simplifies with meshoptimizer and then **measures** the distance both ways. A part smaller than the error becomes a box with its name; nothing disappears |
| `x3dcesium/serialize.py` | the only file that knows 3D Tiles: EXT_mesh_features, EXT_instance_features, EXT_structural_metadata, EXT_mesh_gpu_instancing. A 2.0 writer would replace this one file |
| `x3dcesium/place.py` | a height must name its datum: `WGS84-ellipsoid` or `NAVD88` (GEOID18, then NAD83(2011) to ITRF2014). No datum, no build |
| `src/x3d-cesium.js` | `openX3D`, `find`, `search`, `highlight`, `hide`, `isolate`, `paint`, `flyTo`, `bindViewpoint`, `on('touch' \| 'over')` from the scene's own sensors, `levels`, `refineDistance` |
| `web/viewer.html` | the runtime with a face |
| `engines/unity/` | the same question for Cesium for Unity. **Not compiled and not run** |

## Two questions, kept apart

**Was it converted faithfully?** `x3dcesium/gate.py` runs on every build. It reads the tiles back with its own decoder: every
source triangle once at the leaves with its name and colour, every name at every level, boxes nested, measured error at or below
declared error.

**Is it true on Earth?** `python3 -m x3dcesium.witness` casts rays at the same X3D as read by *Blender* (another parser,
tessellator and glTF writer), places the camera from the stated coordinates and not from the tileset, and asks a viewer what is
under each pixel. Two viewers answer: CesiumJS 1.148.1 through its pick buffer, and 3DTilesRendererJS 0.5.5 on three.js by CPU rays.

Results of 2 January 2027, headless Chromium on SwiftShader (no GPU, so **no speed is claimed**). Receipts are in `receipts/`.

| scene | viewer | pixels asked | wrong part | wrong place | sky pixels that hit something |
|---|---|---|---|---|---|
| Confluence, 111 parts | CesiumJS | 288 | 0 | 0 | 0 of 120 |
| Confluence, 111 parts | 3DTilesRendererJS | 288 | 0 | 0 | 0 of 120 |
| Cathedral, 1,218 parts | CesiumJS | 202 | 0 | 0 | 0 of 80 |
| Cathedral, 1,218 parts | 3DTilesRendererJS | 202 | 0 | 0 | 0 of 80 |
| Loom Quarter, 11,017 parts | CesiumJS | 146 | 0 | 0 | 0 of 60 |
| Loom Quarter, 11,017 parts | CesiumJS, coarse levels at 16 px | 372 | 0 | not asked | 0 of 60 |
| Loom Quarter, 11,017 parts | 3DTilesRendererJS | 146 | 0 | 0 | 0 of 60 |
| Loom Quarter, 11,017 parts | 3DTilesRendererJS, coarse levels at 16 px | 372 | 0 | not asked | 0 of 60 |

| scene | source | tiles | leaves, gzip | triangles drawn | level errors |
|---|---|---|---|---|---|
| Confluence, 111 parts | 0.57 MB X3D | 1 | 0.03 MB | 11,292 | one level |
| Cathedral, 1,218 parts | 1.13 MB X3D | 9 | 0.59 MB | 1,254,048 | all at or below the declared error |
| Loom Quarter, 11,017 parts | 1.26 MB X3D | 25 | 1.85 MB | 2,953,152 | all at or below the declared error |

The official 3d-tiles-validator 0.6.1 reports 0 errors and 0 warnings on all three.

Planted faults (`tools/fault_matrix.py`):

| fault | gate | viewers |
|---|---|---|
| names moved to the next part, finest level | caught | caught, every pixel |
| names moved, coarse levels only | caught | caught at 16 px error |
| one copy drawn on top of another | caught | **can be missed**: pixels are a sample. The gate counts every part |
| 33 m too high, latitude and longitude swapped, z-up | passes, as it should: it does not know the place | caught |

Heights are held to the National Geodetic Survey, not to PROJ: two published marks for the geoid step (2 mm) and the CORS antenna
BLA1 in Blacksburg, published in both frames, for the frame step (3 cm). At the Drillfield an ellipsoid height is the NAVD88 height
minus 33.20 m. The -32.6 m used in geotiling v1 is 0.6 m off; that is within its 30 m terrain and not worth a rebuild.

## Limits

- Triangles only. Lines, points, text and animation are counted in `dropped`. Scripts and ROUTEs do not run here.
- One flat frame per tileset: 0.13 m of curvature at the edge of a 2.5 km town. A larger area needs several roots.
- Geometry is not compressed. meshopt or Draco after feature ids is the next saving; instancing came first because it is larger.
- No speed on a real GPU was measured. CesiumJS fetched and drew up to 758 primitives for the town; that number is the thing to watch.
- Identity was checked in two web viewers. Unity, Unreal and O3DE are open.

## Next, in order

1. Terrain: X3D `GeoElevationGrid` to tiles with skirts, so a building and its ground come from one file.
2. Compression after features, with the same gate.
3. Two MCP tools in x3d_mcp over this package: build, and ask a viewer.
4. Occurrence names that survive an edit (today they are positions in the file).
5. The Unity witness on a machine with Unity.
