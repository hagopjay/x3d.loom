# Super CAD: where this can go

*24 December 2026. Written after building the bridge, so the insights below are things that happened, not guesses. The ideas for the future are ideas. Each one says how we would know it worked.*

## The idea in one paragraph

Every CAD program thinks in smooth surfaces with sharp boundaries. Almost every 3D format throws that away and keeps triangles. X3D does not have to. It has long had nodes for assemblies, parts and faces ([CADGeometry](https://www.web3d.org/documents/specifications/19775-1/V4.0/Part01/components/CADGeometry.html)), and it has smooth trimmed surfaces. We found nobody who had plugged the one into the other. We now have, and it means one X3D file can hold **the true shape, how it moves, what it weighs, the program that made it, and the proof that it is right**. We know of no CAD format that does all five. That is the opening.

## What stands today

| | Measured |
|---|---|
| STEP to X3D and back | 39 of 39 public test solids came back closed and valid, all 1,666 faces, volume within 3 parts in 10 million |
| Three CAD kernels in one file | a hand-crank gearbox of 14 parts from OpenCASCADE, monsterTruck and OpenSCAD. 1,018 exact faces, no triangles |
| File size | 4.1 MB as exact X3D, 7.7 MB as STEP, for the same shapes and rules |
| Live CAD in a web page | monsterTruck cuts a set of gears in under half a second and writes X3D and STEP |
| Blender | paints and moves exact parts without changing one digit of their shape. Two edits that would have damaged a part were refused |
| Tolerances | 643 of 643 rules on 15 public NIST parts go from STEP to X3D and back. The gearbox works out by itself whether it still fits at its worst |
| Judged by | a ruler that shares no code with any kernel, a physics engine, finite elements, fat parts built for real, and nine planted faults, all caught |

## Eight things we did not know this morning

**1. The file can be valid and the shape still wrong.** X3D wants each control point already multiplied by its weight. Forget that and a cylinder swells like a tulip. The file passes its schema. Our own reader, which made the same mistake backwards, said the round trip was perfect. Only a look at the picture gave it away. *Lesson: a round trip proves nothing if the same hand wrote both directions.*

**2. The referee needs a referee.** OpenCASCADE's ordinary volume tool was 0.9 % off on a plain cylinder once it was written as a smooth spline. Its careful version was 0.018 % off on a gear while claiming one part in a billion. So we wrote our own ruler from two theorems of school calculus. It agrees with the textbook to about fifteen digits.

**3. The weakest part was not the teeth.** Everybody looks at gear teeth. In this gearbox the shaft gave out first, where a flat is cut into it for the crank. It had a safety factor of 1.3 where we had asked for 1.5. It is now 1 mm thicker and stands at 1.76. The teeth stood at 1.83, and gave some of that away for room to turn (1.63).

**4. Round is a decision.** OpenSCAD says a circle is a polygon with `$fn` sides. We read the same program and write a true circle. As OpenSCAD's own mesh gets finer it closes in on our answer, with the error dropping to a quarter at every doubling. That is the signature of the right limit.

**5. Kernels do not need to talk to each other. They need a table to meet at.** OpenCASCADE is C++, monsterTruck is Rust, OpenSCAD is a small language of its own. None knows the others. Each only had to learn X3D once. With three kernels that saves little. With ten it is ten bridges in place of forty-five.

**6. Numbered edges are the secret ingredient.** Two faces that touch must share one edge, or there is a crack. X3D has no word for that. A short list of numbers in each face's metadata says it, and any reader can close the solid. Readers that do not know the numbers just ignore them.

**7. The printer is the loosest tolerance.** The first gear teeth left room for 0.09 mm of swelling on each surface. The printer promises ± 0.3 mm on a size, which is 0.15 mm on each surface. All our fifteen digits stop mattering at the shop door. *The exact file is not the end of accuracy. It is the thing you measure the real part against.*

**8. The program is the part.** The knob carries its own OpenSCAD source inside the X3D file. Somebody in Blender typed "8 grooves, 32 mm" and the kernel cut a new exact knob. A mesh can only be stretched. A recipe can be asked a new question.

## X3D's treasures, and what each one means in CAD

This is the heart of it. X3D has spent more than twenty years collecting things that CAD programs do not have.

| X3D already has | In CAD that becomes | Status |
|---|---|---|
| CADAssembly, CADPart, CADFace | the parts tree, down to a single face with a name | **working** |
| NurbsTrimmedSurface | the exact shape | **working** |
| ProtoDeclare (a node you define yourself) | a part with sliders | **working** for OpenSCAD parts |
| ROUTE, TimeSensor, interpolators | a mechanism that really turns, in the file | **working** |
| RigidBody and joints | the same machine for a physics engine, with true masses | **working** |
| Metadata | who made it, from what, checked by whom | **working** |
| TouchSensor | click the crank and it comes apart | **working** |
| LOD | exact up close, light from afar | next |
| VolumeRendering | the stress inside a part, or a CT scan of the printed one | next |
| HAnim | a hand on the crank: does it reach, is it strong enough? | next |
| Geospatial | the machine standing on its real site, in the building model | later |
| GaussianSplats (4.1 draft) | a phone scan of what was really built, laid over what was meant | later |
| Sound | hear a gear mesh go wrong | later |

## What to build next

### Soon: each is one working session

**A. Tolerances that travel. Done, 24 December 2026.** The rules hang on the CADFace they belong to, show themselves in 3D, and go to STEP and back. The gearbox reports by itself that ± 0.3 mm printing breaks the first design, by 0.30 mm at the crank, and names eight sizes to change. The changed design fits at its worst. What it taught us:
- **The gears were not the worst fit.** Everyone looked at the teeth. The crank on its shaft was nearly three times as tight, and three fits had no room at all even with perfect parts.
- **The check found a missing part of the design.** Nothing stopped the drum from turning on the carrier. It is glued now.
- **Room costs play.** The crank now wobbles 10 degrees. A gearbox that should feel tight needs a better machine shop, or a fit that is reamed by hand.
- **A CAD kernel can lose a tolerance without a word.** Ours wrote a fit grade two steps too loose, and in an assembly it measured every part from the first part's face. Only a second reader that shares no code with it noticed.

*Next on this road:* the bonus of maximum-material rules, press fits, and a stack-up that knows the parts bend.

**B. Put the bridge inside our Blender add-on.** Today the add-on reads exact surfaces and cannot write them. The trick from today (Blender sends back only what changed) fits in as an export option. *Test:* open, paint, save, and the shape's fingerprint is the same.

**C. Two kernels, one answer.** Let monsterTruck and OpenCASCADE both run the same recipe, and compare. Where they agree to ten digits, trust it. Where they do not, one of them has a bug, and we have a gift for its authors. Today already gave us two such findings.

**D. Stress you can walk into.** We already compute the stress in the shaft. Put it back in the X3D file as a volume, using the volume work from this same thread. *Test:* the highest value in the picture sits where the solver says.

**E. The exact viewer.** Our `x3d.wgpu` has code for trimmed surfaces. Feed it the gearbox and let the graphics card work out every curve at every zoom level. No triangle you can ever see.

### Then: each is a project

**F. The part that was measured.** Print the gearbox. Scan it. Lay the scan over the exact shape and colour every spot by how far it is off. With triangles you cannot tell whether an error is in the print or in the model. With exact shapes you can. Then feed the error back: shrink the teeth by what this printer adds, and print again. *Test:* the second print turns freely and the first did not.

**G. An engineer agent with a judge.** Language models write CAD programs, and they fail in a telling way. In [a 2026 benchmark](https://arxiv.org/html/2605.18430v1), about 15 % of simple parts failed to build, and 70 to 90 % of hard ones. What is missing is not a better writer. It is a judge that says *not closed, 2 % too heavy, the shaft breaks, the pin will not go in*. We have just built that judge. Put them in a loop: ask, build, weigh, stress, refuse, try again. *Test:* give it "a 5:1 gearbox under 150 g for a 50 N hand" and accept only what passes every gate.

**H. Joints that know what they are.** Today the gears turn because we worked out the ratio. A real assembly says "this hole sits on that pin" and the motion follows. X3D's joints are the natural home. *Test:* change the tooth count and the motion corrects itself.

**I. A person in the machine.** Ada stands at the crank. Can she reach it? Is 50 N comfortable for a minute, or for ten? Her joints and the crank are solved together in one physics engine. The big CAD suites sell this as a costly extra. X3D has people built in.

**J. Shapes that grow.** Let the computer remove every gram that carries no load, then turn the bony result back into smooth exact faces that a CAD program will open. That last step is where most tools hand you a lump of triangles.

### The ambition

**K. One file, from idea to scrap.** Today a machine lives in a dozen files that disagree: the CAD model, the drawing, the simulation, the print file, the manual, the inspection report. Suppose it is one X3D scene. The recipe is in it. So are the exact shape, the tolerances, the strength proof with its receipt, the exploded view that serves as the manual, the scan of serial number 0042, and the log of its repairs. Any browser opens it. In thirty years it can still be read, because it is text and an ISO standard.

**L. The machine that updates its own model.** Sensors on the real gearbox feed the X3D twin. The wear on its teeth is worked out, not guessed, on the exact shape. The file orders its own spare part, and the spare is cut to fit the *worn* mate.

**M. Make it the standard way.** This is the boldest one and perhaps the most reachable. The timing is unusual:
- [glTF 2.1](https://www.khronos.org/blog/introducing-gltf-2.1-with-complex-scenes?mc_cid=0825f877b9) (June 2026) is announced as a delivery format, and the announcement does not mention exact CAD shapes. One company, Zoo, [has proposed an extension](https://zoo.dev/gltf-format-extension) for them.
- [The OpenUSD alliance's update](https://www.linuxfoundation.org/press/aousd_prmarch2026) (March 2026) talks about linking CAD to simulation and does not mention exact shapes either.
- [NIST's own STEP to X3D translator](https://github.com/usnistgov/stp2x3d) turns every face into triangles. We read its source to be sure.

X3D needs **no new nodes** for this. It needs a short agreement: which metadata names to use, how to number edges, and a set of test files that everyone must pass. We have the names, the numbers and the first test files. We could write that up as a recommended practice and offer it to the Web3D Consortium, with NIST's translator as the first tool we help to upgrade.

## If it were my choice

**G, then F.** Tolerances came first, because without them an exact shape is only a pretty shape. Now the agent with a judge, because every part it makes also tests the bridge. Then the printed and measured gearbox, because it is the first time all of this touches the real world, and nothing persuades like a crank you can turn. **M** can run quietly alongside from day one.

## What could go wrong

- **monsterTruck is young.** It builds clean parts beautifully. Where it cuts one curved solid from another, its edges are about 2 thousandths of a millimetre off, and cutting holes in a lathe-turned disc once gave us an invalid solid. We drew that part another way.
- **Only one web viewer was tried.** X_ITE draws everything here. Our big gearbox took about 19 seconds to open on this computer, which has no graphics card. The light version took under 3. Ordinary computers will be faster, but nobody has measured that yet.
- **Free-form shapes are thinly tested.** Our test files are machine parts. A car body or a shoe sole is a different animal.
- **OpenSCAD is not all covered.** Minkowski sums, twisted extrusions and most hulls still fall back to flat facets. The receipt lists each one.
- **Not signed off.** No engineer has reviewed the gearbox. The tooth forces are simple formulas and one finite element model, with no wear, heat, shock or fatigue.

## Questions for you

None of these blocks anything. My default is what I will assume if you say nothing.

1. **Who is this for first?** Makers who print things, engineers who live in STEP, or the X3D community? *Default: makers, because they can hold the result.*
2. **Do you have a 3D printer, or a print service you like?** It decides whether F is next month or next year. *Default: we send one sun and one planet to a service.*
3. **Is monsterTruck the future kernel, or one guest among several?** *Default: a guest with the best seat, because it is the only one of the three that runs inside a web page this easily.*
4. **Should the agent be allowed to invent parts, or only change ones that already passed?** *Default: change first, invent later.*
5. **Do you want the recommended practice (M) to go out under your name to the Web3D Consortium?** *Default: I draft it and nothing leaves until you say so.*
6. **What object would make your sizzle reel?** The gearbox proves the point, but a prosthetic hand, a watch or a violin would move people. *Default: a watch. It is all gears, it is tiny, and the exactness shows.*

## Words used here

- **Kernel:** the engine inside a CAD program that does the geometry. OpenCASCADE, monsterTruck and Parasolid are kernels. FreeCAD and Onshape are programs built on one.
- **B-rep** (boundary representation): describing a solid by its skin: smooth faces, the edges where they meet, and the corners.
- **NURBS:** a smooth curve or surface steered by a few control points. Unlike most curves it can be a perfect circle. Each point has a **weight**, which says how strongly it pulls.
- **Trimmed surface:** a smooth sheet with a boundary drawn on it, like cloth with a pattern to cut along.
- **Tessellation:** chopping smooth shapes into triangles so that a graphics card can draw them.
- **STEP:** the ISO file format that nearly every CAD program can read and write. **AP242** is its modern dialect.
- **Tolerance:** how wrong a dimension may be before the part is scrap. **PMI** is the name for tolerances and notes attached to a 3D model and not to a paper drawing.
- **Involute:** the curve a taut string draws as it unrolls from a drum. Gear teeth have this shape, so they roll smoothly even if the shafts sit slightly too far apart.
- **Planetary gear:** a sun gear in the middle, planets round it, a toothed ring outside. Compact and strong.
- **Finite elements (FEA):** cutting a part into thousands of small pieces and solving how each one stretches.
- **Safety factor:** strength divided by load. At 1 it breaks.
- **Receipt:** a small file that says what was checked, by what, and what failed.
