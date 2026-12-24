# The Forge: one scene, seven engine setups, Blender and X3D

You describe a scene once. The Forge runs it in MuJoCo, Box3D, Rapier, Bullet, Jolt or our own Flop Lab solver, measures it against an exact answer, and carries it into Blender as keyframes and into X3D 4.0 as a file that plays and still holds the physics. 24 December 2026.

## Which engine for which job

| Job | Use | Why | Evidence |
|---|---|---|---|
| Games: ropes, chains, stacks | **Box3D**, 4 inner steps; 16 for stiff ropes | Passes chain, crates and both towers, repeats to the last bit, and was the fastest here on the chain and the crates | measured |
| Games: general worlds, large scenes | **Rapier**, **Jolt** or **PhysX** | They are among the leaders in [our 18-engine Physics Arena](https://hagopjay.github.io/x3d.demo/demos/rigid-engines/v2/index.html), with 5 to 7 passes out of 9 | arena |
| Robots, cables, contact control | **MuJoCo**, RK4 when springs matter | Most exact on the chain, the bounce and the ropes. Joints and pull-only tendons are built in | measured |
| Robot learning on a GPU | **Newton** | Runs MuJoCo's and other solvers in parallel on a GPU | [its release notes](https://github.com/newton-physics/newton/releases); not run on a GPU here |
| Something very heavy on something light | **Chrono** | The only one of 18 to pass that test in the arena | arena |
| Tensegrity: shape and tension | the loom's **statics**, then MuJoCo or Box3D | Statics gives the exact answer; the engines show what happens when it is hit or cut | measured |
| Bungees and trampolines, real numbers | **MuJoCo** or **Bullet** | The others lose height in every bounce | measured |
| Stress in a part | **scikit-fem** on a **Gmsh** mesh | Open, scriptable, within 0.5 % of three textbook answers | measured |
| Beams, frames, earthquakes | **PyNite**, **OpenSees** | Made for it. OpenSees agrees with the loom's footbridge | loom |
| CAD parts | **Gmsh's OpenCASCADE kernel**, STEP out | The tower's joint is generated from the loads it carries | measured |
| Tumbling props inside Blender | **Blender's own rigid bodies**, 16 steps | Holds the chain and the crates. It has no rope | measured |

**The combination:** Box3D while people play, MuJoCo as the referee, statics and finite elements for engineering numbers, Blender to build and film, X3D to keep and share.

## What was measured

Five cases, seven setups, 4 and 16 inner steps per 1/60 s: 70 runs, each run twice. All 70 repeated to the last bit on this machine. One planted fault per case, and all five were caught. Limits are in [limits.json](limits.json); they were written after a first look and before the run of record.

Passes at 4 / 16 inner steps:

| | MuJoCo | MuJoCo RK4 | Box3D | Rapier | Bullet | Jolt | Flop Lab | Blender's own |
|---|---|---|---|---|---|---|---|---|
| Four people and a 200 kg hook, against the exact pendulum | ✓ ✓ | ✓ ✓ | ✓ ✓ | ✓ ✓ | ✓ ✓ | ✓ ✓ | ✓ ✓ | ✓ ✓ |
| Six crates, 30 s, nothing allowed to sleep | ✓ ✓ | ✓ ✓ | ✓ ✓ | ✓ ✓ | ✓ ✓ | ✓ ✓ | ✗ ✗ | ✗ ✓ |
| Bungee, against the exact bounce | ✓ ✓ | ✓ ✓ | ✗ ✗ | ✗ ✗ | ✓ ✓ | ✗ ✗ | ✗ ✗ | no rope |
| Tensegrity tower, light rope | ✗ ✓ | ✓ ✓ | ✓ ✓ | ✗ ✓ | ✗ ✓ | ✗ ✗ | ✗ ✗ | no rope |
| Tensegrity tower, rope ten times stiffer | ✗ ✓ | ✗ ✓ | ✗ ✓ | ✗ ✗ | ✗ ✓ | ✗ ✗ | ✗ ✗ | no rope |

Box3D costs 0.02 ms a frame on the chain and 0.19 ms on the light tower at 16 steps, on a 4-core cloud machine without a GPU. Rapier's and Bullet's tower times include a Python loop for the ropes, so they say nothing about those engines' speed.

Not explained: Jolt holds the right tension on the light tower at 16 steps, but the tower drifts and turns by about 5 cm on the frictionless floor.

## The tower

Nine aluminium struts that never touch, 39 ropes, 3.7 m tall, 28 kg. `T`, `V`, `D`, `L`, `U` are the rope groups; `X` are twelve spares we added.

- **Cut each rope in turn**, feet pinned, in Box3D and MuJoCo. Only the twelve saddle ropes, `D`, ever bring the classic tower down. The two engines each name nine of the twelve, and not the same nine, so treat all twelve as critical. With the spares no single cut brings it down in either.
- **A 75 kg jumper on the crown.** Five setups agree within 1 %: the hardest-pressed strut takes 4.8 kN. Euler buckling for that tube is 33.6 kN on the longest strut, seven times more.
- **The joint on that strut end**, drawn by the CAD kernel with one stub for each rope, loaded with the ropes' pulls at the worst instant. Peak stress 14.5 MPa, 0.8 % from the next coarser mesh, against about 240 MPa yield for 6061-T6. It is far heavier than it needs to be.

This is a study, not a certified design. Wind, people climbing, rope terminations, welds, fatigue and the ground are not in it.

## Use it

```bash
pip install mujoco==4.2.0 rapier3d==0.36.1 pybullet==3.2.7 scikit-fem==12.0.2 gmsh==5.0.0 pyamg scipy pytest
(cd js && npm install)
python bench.py                      # 70 runs and 5 planted faults, about 75 s
python study.py all                  # finite elements, every cut, the jump: about 70 s
python -m forge x3d scenes/trampoline.json out.x3d box3d
python scout.py                      # has any engine moved?
python -m pytest tests -q             # the Blender tests skip unless bpy is installed too
```

On a bare Linux machine Gmsh also needs `libglu1-mesa libxcursor1 libxinerama1 libxft2`. Tests and tools need Node 22.

**In Blender 5:** install `blender/x3d_forge.py` as an add-on and open the Forge tab in the sidebar. Set this folder and a Python with the engines. Then add a tower, or select two rigid bodies and press *Rope between two bodies*. Choose an engine and press *Solve and bake*. The motion arrives as keyframes and each rope wears its tension as a colour. *Solve and export X3D* writes the file. It is tested in the bpy 5.3.1 module, not yet by hand in Blender's window.

**In a game:** [kit/](kit/) has the Box3D module, the scenes, hands that slip at a set load, and the rules.

**In X3D:** bodies, colliders and ball joints are standard RigidBodyPhysics. X3D 4.0 has no rope or spring joint, so ropes and cuts travel as metadata, and the collection is switched off so that a viewer does not drop the tower. The motion plays through ordinary interpolators. Read back, the scene is identical and solves to the same hash.

## What we learned

1. **An engine that takes a frequency instead of a stiffness has to be told again as things move.** Box3D's ropes were tuned once at the start. Every standing test passed, and in the jump the bungees pulled half of what they should. Four engines agreeing against one is what showed it.
2. **A standing structure is a weak test.** Add one case where the geometry changes a lot.
3. **Making bodies in another order changes the last bits.** The motion is the same, the hash is not. Fix the order before you promise a replay.
4. **More inner steps beat more iterations for stiff ropes.** At 4 steps no engine held the stiff tower; at 16 four setups did.
5. **An implicit spring is stable because it eats energy.** Good for a game, wrong for a bungee calculation.
6. **Judge an engine through its real build.** An early third-party Python wrapper of Box3D drifted 26 mm at the grips; the WASM build of the engine itself drifts 1 mm.

## Open

- Speed on a phone, and anything on a GPU.
- [Blender's experimental XPBD solver node](https://developer.blender.org/docs/features/nodes/xpbd_solver/): it documents edge lengths and rods but no pull-only rope, so it has not been tried here.
- Rapier's new soft bodies, and a whole ragdoll with limited joints and motors in Box3D.
- Fluids, cloth and contact between flexible parts.

Engines' licences: MuJoCo, Rapier (Apache-2.0); Box3D, Jolt (MIT); Bullet (zlib). Check OpenSees' own terms before shipping it: it is not under a standard open licence.
