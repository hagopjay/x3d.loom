# scenes-260, visible nodes: engine vs X_ITE (object-pixel MAE, 0-255)

Judge AGREE<=2, NEAR<=8, FAR>8. BLANK = X_ITE and the engine both draw nothing (no content compared).

| node | component | xsd | three | wgpu | x3dcpp |
|---|---|---|---|---|---|
| AcousticProperties | Shape | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| Appearance | Shape | ok | AGREE 0.128 | AGREE 0.678 | AGREE 0.678 |
| Arc2D | Geometry2D | ok | AGREE 0.0 | **FAR 30.193** | **FAR 126.968** |
| ArcClose2D | Geometry2D | ok | AGREE 0.0 | NEAR 2.37 | NEAR 5.48 |
| Background | EnvironmentalEffects | ok | **FAR 14.153** | **FAR 14.237** | **FAR 14.319** |
| Billboard | Navigation | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| BlendedVolumeStyle | VolumeRendering | ok | AGREE 1.0 | **FAR 37.858** | **FAR 23.969** |
| BoundaryEnhancementVolumeStyle | VolumeRendering | ok | NEAR 2.011 | **FAR 14.42** | **FAR 149.245** |
| Box | Geometry3D | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| CADAssembly | CADGeometry | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| CADFace | CADGeometry | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| CADLayer | CADGeometry | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| CADPart | CADGeometry | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| CartoonVolumeStyle | VolumeRendering | ok | NEAR 2.033 | **FAR 80.528** | **FAR 113.204** |
| Circle2D | Geometry2D | ok | AGREE 0.0 | **FAR 28.486** | **FAR 117.949** |
| ClipPlane | Rendering | ok | AGREE 0.936 | AGREE 0.816 | AGREE 1.352 |
| Collision | Navigation | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| Color | Rendering | ok | AGREE 0.408 | AGREE 0.016 | NEAR 2.012 |
| ColorRGBA | Rendering | ok | **FAR 83.457** | AGREE 0.016 | NEAR 2.012 |
| ComposedCubeMapTexture | CubeMapTexturing | ok | **FAR 252.967** | NEAR 2.033 | NEAR 2.033 |
| ComposedShader | Shaders | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| ComposedTexture3D | Texturing3D | ok | **FAR 252.967** | NEAR 2.033 | NEAR 2.033 |
| ComposedVolumeStyle | VolumeRendering | ok | AGREE 0.713 | **FAR 147.692** | **FAR 117.529** |
| Cone | Geometry3D | ok | AGREE 1.542 | NEAR 4.98 | NEAR 5.472 |
| Coordinate | Rendering | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| CoordinateDouble | Rendering | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| Cylinder | Geometry3D | ok | NEAR 3.837 | NEAR 3.016 | NEAR 4.014 |
| DirectionalLight | Lighting | ok | AGREE 0.252 | AGREE 0.409 | AGREE 1.217 |
| Disk2D | Geometry2D | ok | AGREE 1.372 | AGREE 1.919 | NEAR 4.907 |
| EdgeEnhancementVolumeStyle | VolumeRendering | ok | AGREE 0.484 | **FAR 108.317** | **FAR 96.119** |
| ElevationGrid | Geometry3D | ok | AGREE 0.0 | AGREE 0.27 | AGREE 1.156 |
| Extrusion | Geometry3D | ok | AGREE 0.0 | NEAR 3.049 | NEAR 3.049 |
| FillProperties | Shape | ok | AGREE 0.0 | **FAR 173.817** | **FAR 230.898** |
| FloatVertexAttribute | Shaders | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| Fog | EnvironmentalEffects | ok | AGREE 0.799 | AGREE 0.466 | AGREE 1.18 |
| FogCoordinate | EnvironmentalEffects | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| FontStyle | Text | ok | **FAR 15.793** | **FAR 178.05** | **FAR 168.829** |
| GeneratedCubeMapTexture | CubeMapTexturing | ok | AGREE 0.333 | AGREE 0.457 | **FAR 13.861** |
| GeoCoordinate | Geospatial | ok | AGREE 0.057 | AGREE 0.0 | AGREE 0.287 |
| GeoElevationGrid | Geospatial | ok | AGREE 0.0 | AGREE 0.358 | AGREE 1.584 |
| GeoLocation | Geospatial | ok | AGREE 0.398 | AGREE 0.914 | AGREE 1.247 |
| GeoOrigin | Geospatial | ok | AGREE 0.398 | AGREE 0.914 | AGREE 1.247 |
| GeoTransform | Geospatial | ok | AGREE 0.0 | **FAR 252.967** | NEAR 2.033 |
| Group | Grouping | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| HAnimHumanoid | HAnim | ok | AGREE 0.459 | AGREE 0.0 | AGREE 0.0 |
| HAnimJoint | HAnim | ok | AGREE 0.459 | AGREE 0.0 | AGREE 0.0 |
| HAnimSegment | HAnim | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| HAnimSite | HAnim | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| ImageCubeMapTexture | CubeMapTexturing | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| ImageTexture | Texturing | ok | AGREE 0.193 | **FAR 36.965** | **FAR 31.046** |
| ImageTexture3D | Texturing3D | ok | **FAR 252.967** | NEAR 2.033 | NEAR 2.033 |
| IndexedFaceSet | Geometry3D | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| IndexedLineSet | Rendering | ok | AGREE 0.0 | NEAR 2.676 | **FAR 145.067** |
| IndexedQuadSet | CADGeometry | ok | AGREE 0.0 | AGREE 0.071 | **FAR 14.077** |
| IndexedTriangleFanSet | Rendering | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| IndexedTriangleSet | Rendering | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| IndexedTriangleStripSet | Rendering | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| IsoSurfaceVolumeData | VolumeRendering | ok | AGREE 0.619 | **FAR 30.121** | **FAR 54.165** |
| LOD | Navigation | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| Layer | Layering | ok | **FAR 15.126** | **FAR 117.843** | **FAR 16.029** |
| LayerSet | Layering | ok | **FAR 14.018** | **FAR 107.247** | **FAR 13.379** |
| Layout | Layout | ok | NEAR 2.516 | NEAR 2.454 | **FAR 43.177** |
| LayoutLayer | Layout | ok | NEAR 4.443 | NEAR 4.117 | NEAR 4.285 |
| LineProperties | Shape | ok | AGREE 0.0 | **FAR 14.224** | **FAR 28.697** |
| LineSet | Rendering | ok | AGREE 0.0 | NEAR 2.676 | **FAR 145.067** |
| LocalFog | EnvironmentalEffects | ok | AGREE 0.0 | AGREE 0.468 | AGREE 1.494 |
| Material | Shape | ok | AGREE 0.193 | AGREE 1.645 | AGREE 1.645 |
| Matrix3VertexAttribute | Shaders | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| Matrix4VertexAttribute | Shaders | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| MovieTexture | Texturing | ok | **FAR 202.162** | AGREE 1.645 | AGREE 1.645 |
| MultiTexture | Texturing | ok | **FAR 135.23** | AGREE 0.683 | **FAR 46.869** |
| MultiTextureCoordinate | Texturing | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| MultiTextureTransform | Texturing | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| NavigationInfo | Navigation | ok | AGREE 0.0 | AGREE 0.825 | AGREE 0.547 |
| Normal | Rendering | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| OpacityMapVolumeStyle | VolumeRendering | ok | AGREE 1.193 | **FAR 11.4** | **FAR 107.672** |
| OrthoViewpoint | Navigation | ok | AGREE 0.647 | AGREE 0.298 | AGREE 1.373 |
| PackagedShader | Shaders | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| PhysicalMaterial | Shape | ok | **FAR 49.754** | AGREE 1.581 | AGREE 1.581 |
| PixelTexture | Texturing | ok | AGREE 0.193 | **FAR 17.548** | AGREE 0.548 |
| PixelTexture3D | Texturing3D | ok | **FAR 252.967** | NEAR 2.033 | NEAR 2.033 |
| PointLight | Lighting | ok | AGREE 0.222 | AGREE 0.41 | AGREE 1.053 |
| PointProperties | Shape | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| PointSet | Rendering | ok | AGREE 0.0 | **FAR 42.667** | **FAR 91.121** |
| Polyline2D | Geometry2D | ok | AGREE 0.0 | NEAR 3.226 | **FAR 142.038** |
| Polypoint2D | Geometry2D | ok | AGREE 0.0 | **FAR 23.273** | **FAR 91.333** |
| ProgramShader | Shaders | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| ProjectionVolumeStyle | VolumeRendering | ok | AGREE 1.193 | **FAR 11.4** | **FAR 81.152** |
| QuadSet | CADGeometry | ok | AGREE 0.0 | AGREE 0.074 | NEAR 4.848 |
| Rectangle2D | Geometry2D | ok | AGREE 0.0 | AGREE 0.074 | NEAR 4.848 |
| ScreenGroup | Layout | ok | AGREE 0.0 | AGREE 0.0 | AGREE 0.0 |
| SegmentedVolumeData | VolumeRendering | ok | AGREE 0.0 | **FAR 255.0** | **FAR 220.667** |
| ShadedVolumeStyle | VolumeRendering | ok | AGREE 0.0 | **FAR 45.81** | **FAR 57.662** |
| ShaderProgram | Shaders | ok | BLANK 0.0 | BLANK 0.0 | BLANK 0.0 |
| Shape | Shape | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| SilhouetteEnhancementVolumeStyle | VolumeRendering | ok | AGREE 1.193 | **FAR 11.4** | **FAR 125.28** |
| Sphere | Geometry3D | ok | AGREE 1.686 | NEAR 2.216 | NEAR 3.831 |
| SpotLight | Lighting | ok | AGREE 0.243 | AGREE 0.432 | AGREE 1.083 |
| StaticGroup | Grouping | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| Switch | Grouping | ok | AGREE 0.743 | AGREE 0.624 | AGREE 1.067 |
| Text | Text | ok | **FAR 28.44** | **FAR 126.874** | **FAR 163.287** |
| TextureBackground | EnvironmentalEffects | ok | **FAR 8.986** | **FAR 136.441** | **FAR 75.216** |
| TextureCoordinate | Texturing | ok | AGREE 0.538 | **FAR 37.688** | **FAR 34.897** |
| TextureCoordinate3D | Texturing3D | ok | AGREE 0.0 | **FAR 50.001** | **FAR 51.016** |
| TextureCoordinate4D | Texturing3D | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| TextureCoordinateGenerator | Texturing | ok | AGREE 0.28 | **FAR 83.359** | **FAR 82.385** |
| TextureProperties | Texturing | ok | AGREE 0.193 | **FAR 21.935** | AGREE 0.685 |
| TextureTransform | Texturing | ok | AGREE 0.193 | **FAR 36.944** | **FAR 31.007** |
| TextureTransform3D | Texturing3D | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| TextureTransformMatrix3D | Texturing3D | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| ToneMappedVolumeStyle | VolumeRendering | ok | AGREE 0.713 | **FAR 147.692** | **FAR 127.015** |
| Transform | Grouping | ok | AGREE 0.0 | AGREE 1.66 | NEAR 2.41 |
| TriangleFanSet | Rendering | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| TriangleSet | Rendering | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| TriangleSet2D | Geometry2D | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| TriangleStripSet | Rendering | ok | AGREE 0.0 | AGREE 0.0 | NEAR 2.198 |
| TwoSidedMaterial | Shape | ok | AGREE 0.193 | AGREE 1.645 | AGREE 1.645 |
| UnlitMaterial | Shape | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| Viewpoint | Navigation | ok | **FAR 13.697** | AGREE 0.359 | **FAR 11.436** |
| ViewpointGroup | Navigation | ok | **FAR 69.284** | AGREE 0.436 | AGREE 1.728 |
| Viewport | Layering | ok | NEAR 5.857 | NEAR 5.778 | NEAR 4.928 |
| VolumeData | VolumeRendering | ok | AGREE 0.0 | **FAR 255.0** | **FAR 220.667** |

X_ITE blank in 1 of 122 visible scenes.

| engine | AGREE | NEAR | FAR | BLANK | no render |
|---|---|---|---|---|---|
| three | 99 | 6 | 16 | 1 | 0 |
| wgpu | 50 | 38 | 33 | 1 | 0 |
| x3dcpp | 25 | 58 | 38 | 1 | 0 |
