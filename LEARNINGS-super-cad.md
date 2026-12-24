# Learnings: exact CAD in X3D (24 December 2026)

Study: [x3d.engineering/super-cad](x3d.engineering/super-cad/README.md). Every line below cost something to find.

1. **Weights belong inside the control points.** X3D's `controlPoint` is homogeneous: x·w, y·w, z·w. X_ITE, X3DOM, FreeWRL, Castle and x3d.wgpu all read it so. Leave it out and a cylinder bulges, the schema is happy, and a reader with the same mistake reports a perfect round trip.
2. **OpenCASCADE's volume tool is not a referee.** Plain `VolumeProperties` was 0.9 % off on a rational cylinder. The adaptive one was 0.018 % off on a spline gear while claiming 1e-9. `weigh.py` integrates over the trimmed face itself.
3. **Number the edges.** Sewing by distance works until two edges lie close together. A 1,018-face part closed only after each face carried the numbers of its edges and corners.
4. **Open up periodic surfaces before writing.** A cylinder with unclamped knots drew as three quarters of a tube. Take the exact segment first.
5. **A closed face needs care on every side.** OpenCASCADE wants the seam as one edge used twice. monsterTruck wants no closed face at all, and even a nearly closed one confuses it: cut every face to 120 degrees or less for it, and join them again on the way back.
6. **An involute stands still where it leaves the base circle.** Its speed there is zero, and every kernel's nearest-point search goes astray. Start the flank 0.2 % further out.
7. **A flat face is only a tilted sheet of paper.** Carry an edge's own curve onto it by a linear map. Sampling and fitting a new curve made files six times fatter and less exact.
8. **A lathe outline has a direction.** Counter-clockwise gave monsterTruck a solid that was inside out, and nothing complained. Its volume was negative.
9. **Straight directions need one screen step.** Cutting `uTessellation` to 1 where the surface is straight took the gearbox from 95 to 19 seconds to open in a browser with software drawing.
10. **`$fn` is a mesh setting, not a shape.** Read the OpenSCAD tree (`.csg`) and build true circles above 12 sides. Below that, people mean a polygon: a hexagon is a nut.
11. **monsterTruck runs in the browser** at 2 MB. Its mesher asks for a clock through wasm-bindgen imports. Six small functions answer that without any generated glue.
12. **Look for the weakest part, not the famous one.** The teeth had margin. The flat on the shaft did not.
