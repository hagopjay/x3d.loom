# Nine ways to know a simulation is right

25 December 2026. Goes with the film of the same name and the eleven X3D files in `scenes/`.

A simulation always gives an answer, and the answer usually looks good. This guide is about telling the right ones from the rest. It holds nine checks, each tried on a real problem, and shows how an X3D file can carry the check with it.

**Study models, not for construction.** No licensed engineer has reviewed them. Numbers come from `results/` unless a link says otherwise.

## Why now

Machines now learn inside simulators, so simulator faults turn into learned faults.

- **The engine gets it wrong and the robot gets the blame.** In a study from October 2026, 40 of 44 failures of one robot policy on five container tasks contained a contact that the physics engine had made up. One fixed threshold in PhysX 5.3.1 caused it ([SIMUGUARD](https://arxiv.org/pdf/2610.41857)).
- **No engine is right everywhere.** GAUGE held Isaac Sim, Genesis and Newton against measurements of real objects in 22 kinds of task and found none faithful throughout. Hard impacts, fast cloth and soft volumes came out worst ([GAUGE](https://arxiv.org/html/2608.05948v1)).

Engineers have two words for the two questions. **Verification** asks if the sums are right. **Validation** asks if they describe the real world, and that needs measurements ([ASME introduction](https://www.asme.org/getmedia/5f70e51a-8cf1-4174-82d9-111b68595f4c/VVUQ-Intro-Module-Combined-v3-Draft2-PDF.pdf)). Everything here is verification. Nobody has built these nine things and measured them.

## The nine ways

| | Way | Tried on | What came out | Use it for |
|---|---|---|---|---|
| 1 | **Compare with an exact formula** | Balls on a cycloid all take 1.187 s from any height | MuJoCo within 0.06 % | Any new engine, setting or converter |
| 2 | **Watch what must never change** | A handle turning over in free fall keeps its energy | After 12 s simple Euler steps gained 2.0 %, Runge-Kutta 3 parts in 10¹⁴ | Satellites, drones, thrown objects, long runs |
| 3 | **No formula? Find a symmetry** | Dominoes 4 times larger must fall at 2 times the speed | 1.99 | Miniatures, scale models, unit mistakes |
| 4 | **Trap the answer between two bounds** | A stone arch on leaning ground | Both bounds say 13.38°. It let go at 13.7° on a table that tilts half a degree a second | Masonry, stability, load limits |
| 5 | **Predict the error, then cancel it** | A crane that stops without swinging | Plain 2.19 m of sway, shaped 0.008 m, badly timed 0.674 m where 0.675 m was predicted | Cranes, robot arms, camera moves |
| 6 | **Find what does not depend on you** | All dampers give a tower the same sway at two speeds | 6.4031 for four very different dampers, and by formula | Tuning, any model with a free setting |
| 7 | **Test the derivative that steers you** | A bridge grown by the computer | Derivative right to 3 parts in 10⁸; 29 % stiffer than the best plain girder tried, same steel | Generative design, machine learning, control |
| 8 | **Keep nature's books balanced** | A dam break through a small town | Right form 5.46 m/s, exact 5.46. Wrong form 4.62 | Floods, heat, game water |
| 9 | **Say the odds first, then count** | A robot throwing at a hoop with unsteady hands | Said 63.6 %, counted 5,087 of 8,000 = 63.6 % | Robots, game balance, quality control |

## What we learned the hard way

**A finer grid can make you surer of the wrong number.** The flood that balances speed instead of momentum gave 4.66, 4.64, 4.63 and 4.62 m/s as the grid got finer. It settles nicely, 15 % too slow. Converging is not the same as being right. Hou and LeFloch explained why [in 1994](https://doi.org/10.2307%2F2153520).

**A test has to be able to fail.** We planted nine faults that an engineer could really make. Two of our first choices were poor. Making the handle's middle inertia 10 % too large hardly changes the flip time, so the exam did not see it. Making one of them 10 % too small describes an object that cannot exist, and MuJoCo refused it. We changed both, and now all nine are caught. If you never see your check turn red, you do not know that it works.

**The model can be right and the question wrong.** The arch let go at 13.7°, not 13.4°. The formula is fine. It asks when the arch *may* fall if held still, and ours was tilting, so it needed a moment. Held still, it stood at 12.9° and fell at 13.2°, a little early, probably because the engine's contacts give slightly.

**Turning up the quality did not help.** Rapier's handle did worse with 40 solver rounds than with its usual 4.

**The exam caught our own mistake.** Our flood file had two clocks. Blender has one timeline, so the flood came back 39 % too slow after opening and saving. The exam turned red before anyone had looked at a picture. The file now has one clock.

## Five engines, eighteen questions

| Question | Expected | mujoco | kamino | rapier | bullet | blender |
|---|---|---|---|---|---|---|
| tautochrone: circle from 15 degrees |  1.192 s | ✓ 1.191 | ✓ 1.192 | ✗ 1.779 | ✓ 1.193 | ✓ 1.192 |
| tautochrone: circle from 30 degrees |  1.207 s | ✓ 1.207 | ✓ 1.21 | ✗ 1.427 | ✓ 1.21 | ✓ 1.208 |
| tautochrone: circle from 45 degrees |  1.234 s | ✓ 1.234 | ✓ 1.24 | ✗ 1.381 | ✓ 1.241 | ✓ 1.235 |
| tautochrone: circle from 60 degrees |  1.274 s | ✓ 1.274 | ✓ 1.284 | ✗ 1.424 | ✓ 1.285 | ✓ 1.275 |
| tautochrone: cycloid from 15 degrees |  1.187 s | ✓ 1.186 | ✓ 1.187 | ✗ 1.717 | ✓ 1.188 | ✓ 1.187 |
| tautochrone: cycloid from 30 degrees |  1.187 s | ✓ 1.187 | ✓ 1.189 | ✗ 1.437 | ✓ 1.19 | ✓ 1.187 |
| tautochrone: cycloid from 45 degrees |  1.187 s | ✓ 1.187 | ✓ 1.192 | ✗ 1.334 | ✓ 1.193 | ✓ 1.188 |
| tautochrone: cycloid from 60 degrees |  1.187 s | ✓ 1.187 | ✓ 1.196 | ✗ 1.326 | ✓ 1.197 | ✓ 1.188 |
| wrench: time between flips, number 1 |  4.075 s | ✓ 4.075 | ✗ 3.362 | ✓ 4.099 | ✓ 4.075 | ✓ 4.075 |
| wrench: time between flips, number 2 |  4.075 s | ✓ 4.073 | ✗ 3.232 | ✗ 3.77 | ✓ 4.074 | ✓ 4.074 |
| dominoes: how much faster the big wave runs |  2 times | ✓ 1.991 | ✓ 2.007 | ✓ 1.996 | ✓ 2.001 | ✓ 1.983 |
| arch-stands: stands | below 0.05 m | ✓ 8.385e-05 | ✓ 0.0002476 | ✗ 0.06223 | ✗ 3.741 | ✗ 3.261 |
| arch-falls: falls | above 0.5 m | ✓ 4.474 | ✓ 3.543 | ✓ 5.131 | ✓ 4.635 | ✓ 3.588 |
| crane: sway left after the mistuned command |  0.6748 m | ✓ 0.6744 | not tried | ✓ 0.6744 | ✓ 0.6744 | ✓ 0.6769 |
| crane: sway left after the plain command |  2.186 m | ✓ 2.188 | not tried | ✓ 2.188 | ✓ 2.188 | ✓ 2.174 |
| crane: sway left after the shaped command |  0.007625 m | ✓ 0.008101 | not tried | ✓ 0.00813 | ✓ 0.008129 | ✓ 0.001746 |
| throw: comes down to the hoop on time |  1.09 s | ✓ 1.089 | ✓ 1.089 | ✓ 1.09 | ✓ 1.089 | ✓ 1.09 |
| throw: goes through the middle of the hoop | below 0 m | ✓ 0.003294 | ✓ 0.003297 | ✓ 0.000828 | ✓ 0.003294 | ✓ 0.001323 |

How to read the misses:

- **Rapier and the balls.** The track is 240 flat pieces. Rapier's ball feels the seams between them, a known trouble called [ghost collisions](https://docs.unity3d.com/Packages/com.unity.physics@1.4/manual/ghost-collisions.html). On one flat slab Rapier is exact. Use one smooth collider where something rolls.
- **Kamino and the handle.** Newton's Kamino solver keeps the energy but flips too early. We think single-precision rounding feeds the flip. We have not proved it.
- **Bullet, Blender and the arch.** Blender uses Bullet. Our settings let the arch stand at 8° and fall at 10°, where it should stand until 13.4°. Do not judge stacked stone with it.
- **Kamino and the crane** was not tried: our bridge to Kamino has no joints yet.

This tests one version, one setting and our own adapters. It ranks nothing.

| If you need | Start with | Because |
|---|---|---|
| Robots, contact, stacked blocks | MuJoCo | All 18 right here |
| Free spin over a long time | MuJoCo with `integrator="RK4"` | No energy drift that we could measure |
| Many robots at once on a graphics card | Newton | Built for it. Ask it these questions first |
| Physics on a web page | Rapier, with smooth colliders | Small, and right on 8 of the 10 questions that have no seams |
| Pictures and film in Blender | Blender's own, or a recording from MuJoCo | Good for everything here but the arch |
| Floods, bridges, towers | A solver made for it, recorded into X3D | A rigid body engine cannot answer these |

## Exams inside X3D

The question is written in X3D's standard physics nodes: bodies, colliders, joints, gravity, friction. The exam sits beside them as metadata: what to measure, what must come out, how close, the formula and its source. Viewers that know nothing about it still play the scene.

That buys three things:

1. **The check travels.** Send the file to another program, another company or another year, and they can ask the same question.
2. **Converters get tested by the physics.** An open and save in Blender is right if the copy still passes. Ten of the eleven files do. The eleventh, the ball track with its 1,920 pieces, was too slow to save, so we stopped it after three minutes and do not know.
3. **Work adds up.** The tenth experiment is cheaper than the first, because the first nine keep checking the shared parts.

Blender drops this metadata today, so `blender_trip.py` puts it back into the copy word for word. Keeping it belongs in the add-on.

## What is new in solvers

- **Newton 1.9** (10 December 2026) adds to its Kamino and VBD solvers, reports how far a solver is from its solution, and has static friction ([changelog](https://raw.githubusercontent.com/newton-physics/newton/main/CHANGELOG.md)). A solver that reports its own error is what way 2 asks for.
- **MuJoCo** gained penetration-free contact for soft bodies and a rod model ([releases](https://github.com/google-deepmind/mujoco/releases)).
- **Vertex Block Descent** aims at games and robots that need soft bodies in real time. Its author says the common XPBD method trades accuracy for speed ([abstract](https://cmis2026.usi.ch/media/com_papers/abstracts/5_chen_CMIS2026_231036.pdf)). We have not tested this.
- **Blender 5.2** brought an experimental XPBD solver node for cloth and hair ([notes](https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/5.2/physics.md)). Worth an exam of its own.

## What to build next, in this order

1. **Keep the exam in the Blender add-on**, both ways, and make long tracks quick to save. It is small, and it turns every open and save into a test.
2. **Run the exams on every change** to the add-on and to the USD, URDF and glTF bridges. The 39 % clock fault would have been caught the day it was written.
3. **Put exams on the scenes we already have**: footbridge, tensegrity, gearbox, Loomhall. Each has a number that maths can say first.
4. **Joints for Kamino, then PhysX and Box3D**, so that the table covers what Omniverse uses.
5. **Soft exams**: a hanging cloth, a bending rod, a bouncing jelly block. GAUGE finds engines weakest there.
6. **One real measurement.** Film a printed ball track or a row of dominoes with a phone. That is the step from verification to validation, and nothing here has taken it.

## Which exam for which work

| You are making | Ask first |
|---|---|
| A game level | Does it still work four times larger, and at half the step? (3) |
| A robot skill | What are the odds, and does the count agree? (9) |
| A CAD part shaped by the computer | Is the derivative right, and does a second program agree? (7) |
| A building or a bridge | What are the bounds, before any simulation? (4) |
| Something on a construction site that swings | What sway remains if the rope is 20 % longer? (5) |
| Water, heat or crowds | Does the total stay the same, and does the front run at the right speed? (8) |
| A converter between two formats | Does the copy pass the original's exam? |

## Limits

- The bridge is one load, linear steel, no buckling and no fatigue. Its STL is for looking at.
- The flood is depth-averaged, on flat ground without friction. The formula holds in an open channel, and the exam measures it in the channel. No formula covers the town.
- The earthquake is made up, on soft ground.
- The throw's errors are bell curves of a size we chose. The arm follows its plan with exact motors, and the spread is put on the ball.
- Masts, columns, ropes, houses and people in the film are scenery.

## Where the ideas come from

Huygens 1673 (the cycloid), Euler and Landau and Lifshitz (the handle), [Dzhanibekov](https://en.wikipedia.org/wiki/Vladimir_Dzhanibekov) 1985 (the nut in orbit), Froude (scaling), Hooke and Milankovitch (the arch), Singer and Seering 1990 ([input shaping](https://dspace.mit.edu/entities/publication/a4b1d339-171a-4641-80c4-85d8c48f166b)), Ormondroyd and Den Hartog 1928 (the damper), Stoker 1957 (the dam break).
