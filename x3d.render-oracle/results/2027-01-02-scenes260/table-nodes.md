# scenes-260, visible nodes: engine vs X_ITE (object-pixel MAE, 0-255)

Judge AGREE<=2, NEAR<=8, FAR>8. BLANK = X_ITE and the engine both draw nothing (no content compared).

| node | component | xsd | three | babylon | wgpu |
|---|---|---|---|---|---|
| AcousticProperties | Shape | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| Appearance | Shape | ok | AGREE 0.128 | AGREE 0.678 | AGREE 0.678 |
| Arc2D | Geometry2D | ok | AGREE 0.0 | **FAR 120.545** | **FAR 30.193** |
| ArcClose2D | Geometry2D | ok | AGREE 0.0 | NEAR 6.339 | NEAR 2.37 |
| Background | EnvironmentalEffects | ok | **FAR 14.153** | **FAR 14.25** | **FAR 14.237** |
| Billboard | Navigation | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| BlendedVolumeStyle | VolumeRendering | ok | AGREE 1.0 | AGREE 0.0 | **FAR 37.858** |
| BoundaryEnhancementVolumeStyle | VolumeRendering | ok | NEAR 2.011 | AGREE 1.064 | **FAR 14.42** |
| Box | Geometry3D | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| CADAssembly | CADGeometry | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| CADFace | CADGeometry | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| CADLayer | CADGeometry | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| CADPart | CADGeometry | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| CartoonVolumeStyle | VolumeRendering | ok | NEAR 2.033 | AGREE 0.0 | **FAR 80.528** |
| Circle2D | Geometry2D | ok | AGREE 0.0 | **FAR 122.974** | **FAR 28.486** |
| ClipPlane | Rendering | ok | AGREE 0.936 | AGREE 1.168 | AGREE 0.816 |
| Collision | Navigation | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| Color | Rendering | ok | AGREE 0.408 | NEAR 2.012 | AGREE 0.016 |
| ColorRGBA | Rendering | ok | **FAR 83.457** | **FAR 85.223** | AGREE 0.016 |
| ComposedCubeMapTexture | CubeMapTexturing | ok | **FAR 252.967** | NEAR 2.033 | NEAR 2.033 |
| ComposedShader | Shaders | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| ComposedTexture3D | Texturing3D | ok | **FAR 252.967** | **FAR 252.967** | NEAR 2.033 |
| ComposedVolumeStyle | VolumeRendering | ok | AGREE 0.713 | AGREE 0.0 | **FAR 147.692** |
| Cone | Geometry3D | ok | AGREE 1.542 | NEAR 6.31 | NEAR 4.98 |
| Coordinate | Rendering | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| CoordinateDouble | Rendering | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| Cylinder | Geometry3D | ok | NEAR 3.837 | NEAR 4.326 | NEAR 3.016 |
| DirectionalLight | Lighting | ok | AGREE 0.252 | AGREE 1.43 | AGREE 0.409 |
| Disk2D | Geometry2D | ok | AGREE 1.372 | NEAR 5.706 | AGREE 1.919 |
| EdgeEnhancementVolumeStyle | VolumeRendering | ok | AGREE 0.484 | AGREE 0.005 | **FAR 108.317** |
| ElevationGrid | Geometry3D | ok | AGREE 0.0 | **FAR 63.966** | AGREE 0.27 |
| Extrusion | Geometry3D | ok | AGREE 0.0 | NEAR 3.049 | NEAR 3.049 |
| FillProperties | Shape | ok | AGREE 0.0 | AGREE 1.016 | **FAR 173.817** |
| FloatVertexAttribute | Shaders | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| Fog | EnvironmentalEffects | ok | AGREE 0.799 | AGREE 1.634 | AGREE 0.466 |
| FogCoordinate | EnvironmentalEffects | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| FontStyle | Text | ok | **FAR 15.793** | **FAR 219.963** | **FAR 178.05** |
| GeneratedCubeMapTexture | CubeMapTexturing | ok | AGREE 0.333 | **FAR 100.151** | AGREE 0.457 |
| GeoCoordinate | Geospatial | ok | AGREE 0.057 | AGREE 0.851 | AGREE 0.0 |
| GeoElevationGrid | Geospatial | ok | AGREE 0.0 | NEAR 2.247 | AGREE 0.358 |
| GeoLocation | Geospatial | ok | AGREE 0.398 | AGREE 0.914 | AGREE 0.914 |
| GeoOrigin | Geospatial | ok | AGREE 0.398 | AGREE 0.914 | AGREE 0.914 |
| GeoTransform | Geospatial | ok | AGREE 0.0 | NEAR 2.033 | **FAR 252.967** |
| Group | Grouping | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| HAnimHumanoid | HAnim | ok | AGREE 0.459 | AGREE 0.0 | AGREE 0.0 |
| HAnimJoint | HAnim | ok | AGREE 0.459 | AGREE 0.0 | AGREE 0.0 |
| HAnimSegment | HAnim | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| HAnimSite | HAnim | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| ImageCubeMapTexture | CubeMapTexturing | ok | AGREE 0.0 | **FAR 252.967** | NEAR 2.033 |
| ImageTexture | Texturing | ok | AGREE 0.193 | **FAR 102.137** | **FAR 31.046** |
| ImageTexture3D | Texturing3D | ok | **FAR 252.967** | **FAR 252.967** | NEAR 2.033 |
| IndexedFaceSet | Geometry3D | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| IndexedLineSet | Rendering | ok | AGREE 0.0 | **FAR 103.245** | NEAR 2.676 |
| IndexedQuadSet | CADGeometry | ok | AGREE 0.0 | **FAR 14.077** | AGREE 0.071 |
| IndexedTriangleFanSet | Rendering | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| IndexedTriangleSet | Rendering | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| IndexedTriangleStripSet | Rendering | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| IsoSurfaceVolumeData | VolumeRendering | ok | AGREE 0.619 | AGREE 0.031 | **FAR 30.121** |
| LOD | Navigation | ok | AGREE 0.0 | **FAR 251.301** | NEAR 2.033 |
| Layer | Layering | ok | **FAR 15.126** | **FAR 18.107** | **FAR 117.843** |
| LayerSet | Layering | ok | **FAR 14.018** | **FAR 78.839** | **FAR 107.247** |
| Layout | Layout | ok | NEAR 2.516 | NEAR 2.501 | NEAR 2.454 |
| LayoutLayer | Layout | ok | NEAR 4.443 | NEAR 4.391 | NEAR 4.117 |
| LineProperties | Shape | ok | AGREE 0.0 | **FAR 76.996** | **FAR 14.224** |
| LineSet | Rendering | ok | AGREE 0.0 | **FAR 103.245** | NEAR 2.676 |
| LocalFog | EnvironmentalEffects | ok | AGREE 0.0 | AGREE 1.728 | AGREE 0.468 |
| Material | Shape | ok | AGREE 0.193 | AGREE 1.645 | AGREE 1.645 |
| Matrix3VertexAttribute | Shaders | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| Matrix4VertexAttribute | Shaders | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| MovieTexture | Texturing | ok | **FAR 202.162** | **no render** | AGREE 1.645 |
| MultiTexture | Texturing | ok | **FAR 135.23** | **FAR 101.452** | AGREE 0.683 |
| MultiTextureCoordinate | Texturing | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| MultiTextureTransform | Texturing | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| NavigationInfo | Navigation | ok | AGREE 0.0 | AGREE 0.855 | AGREE 0.825 |
| Normal | Rendering | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| OpacityMapVolumeStyle | VolumeRendering | ok | AGREE 1.193 | AGREE 0.0 | **FAR 11.4** |
| OrthoViewpoint | Navigation | ok | AGREE 0.647 | AGREE 1.048 | AGREE 0.298 |
| PackagedShader | Shaders | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| PhysicalMaterial | Shape | ok | **FAR 49.754** | **FAR 57.644** | AGREE 1.581 |
| PixelTexture | Texturing | ok | AGREE 0.193 | AGREE 0.548 | AGREE 0.548 |
| PixelTexture3D | Texturing3D | ok | **FAR 252.967** | **FAR 252.967** | NEAR 2.033 |
| PointLight | Lighting | ok | AGREE 0.222 | AGREE 1.095 | AGREE 0.41 |
| PointProperties | Shape | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| PointSet | Rendering | ok | AGREE 0.0 | **FAR 111.083** | **FAR 42.667** |
| Polyline2D | Geometry2D | ok | AGREE 0.0 | **FAR 93.14** | NEAR 3.226 |
| Polypoint2D | Geometry2D | ok | AGREE 0.0 | **FAR 99.056** | **FAR 23.273** |
| ProgramShader | Shaders | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| ProjectionVolumeStyle | VolumeRendering | ok | AGREE 1.193 | AGREE 0.0 | **FAR 11.4** |
| QuadSet | CADGeometry | ok | AGREE 0.0 | NEAR 4.848 | AGREE 0.074 |
| Rectangle2D | Geometry2D | ok | AGREE 0.0 | NEAR 4.848 | AGREE 0.074 |
| ScreenGroup | Layout | ok | AGREE 0.0 | AGREE 0.0 | AGREE 0.0 |
| SegmentedVolumeData | VolumeRendering | ok | AGREE 0.0 | AGREE 0.0 | **FAR 255.0** |
| ShadedVolumeStyle | VolumeRendering | ok | AGREE 0.0 | AGREE 0.0 | **FAR 45.81** |
| ShaderProgram | Shaders | ok | BLANK 0.0 | BLANK 0.0 | BLANK 0.0 |
| Shape | Shape | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| SilhouetteEnhancementVolumeStyle | VolumeRendering | ok | AGREE 1.193 | AGREE 0.0 | **FAR 11.4** |
| Sphere | Geometry3D | ok | AGREE 1.686 | NEAR 4.099 | NEAR 2.216 |
| SpotLight | Lighting | ok | AGREE 0.243 | AGREE 1.15 | AGREE 0.432 |
| StaticGroup | Grouping | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| Switch | Grouping | ok | AGREE 0.743 | AGREE 0.827 | AGREE 0.624 |
| Text | Text | ok | **FAR 28.44** | **FAR 177.174** | **FAR 126.874** |
| TextureBackground | EnvironmentalEffects | ok | **FAR 8.986** | AGREE 0.248 | **FAR 136.441** |
| TextureCoordinate | Texturing | ok | AGREE 0.538 | AGREE 1.938 | **FAR 33.005** |
| TextureCoordinate3D | Texturing3D | ok | AGREE 0.0 | NEAR 3.923 | AGREE 0.0 |
| TextureCoordinate4D | Texturing3D | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| TextureCoordinateGenerator | Texturing | ok | AGREE 0.28 | NEAR 2.615 | **FAR 66.692** |
| TextureProperties | Texturing | ok | AGREE 0.193 | **FAR 102.137** | AGREE 0.685 |
| TextureTransform | Texturing | ok | AGREE 0.193 | AGREE 0.823 | **FAR 31.019** |
| TextureTransform3D | Texturing3D | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| TextureTransformMatrix3D | Texturing3D | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| ToneMappedVolumeStyle | VolumeRendering | ok | AGREE 0.713 | AGREE 0.0 | **FAR 147.692** |
| Transform | Grouping | ok | AGREE 0.0 | NEAR 2.996 | AGREE 1.66 |
| TriangleFanSet | Rendering | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| TriangleSet | Rendering | ok | AGREE 0.0 | **FAR 239.185** | AGREE 0.0 |
| TriangleSet2D | Geometry2D | ok | AGREE 0.0 | NEAR 4.617 | AGREE 0.0 |
| TriangleStripSet | Rendering | ok | AGREE 0.0 | **FAR 239.185** | AGREE 0.0 |
| TwoSidedMaterial | Shape | ok | AGREE 0.193 | AGREE 1.645 | AGREE 1.645 |
| UnlitMaterial | Shape | ok | AGREE 0.0 | NEAR 2.033 | NEAR 2.033 |
| Viewpoint | Navigation | ok | **FAR 13.697** | **FAR 13.696** | **FAR 13.695** |
| ViewpointGroup | Navigation | ok | **FAR 77.746** | AGREE 1.32 | AGREE 0.436 |
| Viewport | Layering | ok | NEAR 5.857 | NEAR 4.801 | NEAR 5.778 |
| VolumeData | VolumeRendering | ok | AGREE 0.0 | AGREE 0.0 | **FAR 255.0** |

X_ITE blank in 1 of 122 visible scenes.

| engine | AGREE | NEAR | FAR | BLANK | no render |
|---|---|---|---|---|---|
| three | 99 | 6 | 16 | 1 | 0 |
| babylon | 37 | 54 | 29 | 1 | 1 |
| wgpu | 52 | 38 | 31 | 1 | 0 |
