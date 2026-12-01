# Learnings: cryo-EM, fusion, folding, earth and cosmos pages from one X3D renderer (30 November to 1 December 2026)

Four self-contained pages (cryo-EM and protein folding; fusion fields; mantle, ice and sea level; cosmology, galaxies and Gaia stars), 15 scenes. Each page writes X3D and draws it with one small WebGL2 renderer, Lux, and shows its witnesses beside failing controls. Lux and the pages are local for now and are not in this repository; nothing here depends on having them.

Grades: **C** Confirmed (re-run for this fold-back on 1 December, tool named), **L** Likely (read in the code or reported by the build session, not re-run), **S** Suspected.

**Rig for every C:** node 23.7.0 on macOS arm64, calling the pages' own physics modules with no page and no GPU. The X_ITE rows: X_ITE 16.6.0 from the CDN, headless Chromium 147, ANGLE on Metal, X3D strings made for the test.

**What is a simulation:** the galaxies, the particle-mesh universe, the folding run and the fusion fields are computed, not observed. The folding is a structure-based C-alpha model that is given its native contacts; it is not AlphaFold output and makes no claim on rates or pathways. Of the cryo page's three built-in density scenes, only EMD-3001 is a measured map; the other two densities (6DNH and 1AAY) are calculated from atoms.

## Measured

| What | Number | Witness | Grade |
|---|---|---|---|
| Near-axis stellarator iota, quasi-helical case | 1.9310972553572907 against 1.93109725535729, difference 7e-16; quasi-axisymmetric case 0.418306910215177 against 0.418306910215178 | the reference values are those of pyQSC's tests as carried in the page; pyQSC itself was not run. Control, axis wobble 1 % larger: 1.939583 | C for the match, L for the source of the references |
| Heliotron div B, scaled by a/B, 60 points | 1.50e-5, 9.22e-7, 5.74e-8 at steps of 2 cm, 1 cm, 5 mm: ratios 16.24 and 16.06, the mark of a fourth-order difference. With a weak magnetic charge added: 0.0747 at all three steps | step convergence; the control stays put when the step shrinks | C |
| Polar ice, sea-level equivalent | Antarctica 58.62 m, Greenland 7.39 m, from the 60 arc-second integrals; published 57.9 ± 0.9 and 7.42 ± 0.05. The 8 km and 5 km polar grids re-run here give 58.69 and 7.39 | not independent: ETOPO 2022 takes its polar beds from BedMachine, which is also behind the published figures. Controls outside the bar: ice below flotation counted 67.2 and 7.53; ice as dense as seawater 67.0 and 8.30; Antarctic shelves counted as grounded 69.4 | C for the two grids, L for the 60 arc-second integrals (stored values, full-resolution download not re-integrated) |
| The same ice with geodetic cells weighted on a sphere (radius 6,371.007 km) | 0.81 % low in Antarctica (58.14 m), 0.77 % low in Greenland (7.33 m) | ratio of cell areas, weighted by ice above flotation | C |
| Gutenberg-Richter b-value | 1.012 ± 0.011 for M ≥ 5.8 (8,840 events), 0.998 ± 0.024 for M ≥ 6.5 (1,718) | USGS catalogue, 1990 to November 2026, magnitude types mixed as catalogued; control with evenly spread magnitudes 0.314 | C |
| S40RTS against land at 150 km, 72 rotations | correlation 0.563, rank 1; turned 180 degrees 0.277 | land from ETOPO, an unrelated data set | C |
| S40RTS at deep earthquakes (52 clusters below 450 km) | +0.99 %, rank 1 of 72; turned 90 and 180 degrees -0.12 % and +0.21 % | hypocentres from the USGS catalogue | C |
| The same two tests with the Condon-Shortley phase missing | land 0.277, rank 12 of 72; deep earthquakes +0.21 %, rank 23 of 72. The unphased map equals the correct one turned by exactly half a turn (largest difference 0). The slow provinces test still passes: -1.30 % "under Africa", -1.02 % "under the Pacific" (correct: -1.02 % and -1.30 %) | same code, phase removed | C |
| Galaxy pair, 4,096 bodies, 600 steps of 0.02 | leapfrog energy drift 0.00098 %; Euler steps of the same length 20.7 % | a double-precision CPU twin of the page's GPU step, all pairs, same start | C |
| Particle-mesh universe, 64³, seed 11, power of the 80 longest waves over linear growth squared | 1.005, 1.017, 1.045 at a = 0.1, 0.2, 0.4; 1.077 at a = 1 | growth integral, not the run | C |
| The same powers over a², the growth law with no dark energy | 0.996 at a = 0.4, 0.668 at a = 1 | the control for the row above | C |
| The start's power spectrum, measured over input | k < 0.9 h/Mpc (12,892 modes): 1.007 from displacement divergence, 1.055 from counting in cells. k 0.9 to 1.4 (34,940 modes): 0.991 and 1.197 | the input spectrum | C |
| Folding, 8 seeds, 300,000 steps each | 1.19, 1.24, 14.56, 8.26, 2.73, 2.50, 1.91, 18.34 Å rms from native: 5 within 3 Å; the page shows the best | all eight re-run; final rms equal to the recorded values to the digits kept | C |
| Folding energy with the heat bath off, dt 0.005, 0.01, 0.02 | rms 0.0125, 0.0506, 0.2019 (each near 4 times the last); velocities nudged by 0.05 % now and then: 5.13 | same start, same 20 time units, sampled at equal times | C |
| EMD-3001 resolution, read from the map's own Fourier cutoff | 1.411 Å against 1.4 Å published; P2₁ screw correlation 1.000000 | control, voxels shuffled: 0.485 Å; control, plain two-fold: -0.006 | C |

## Rules

| # | Rule | Evidence | Grade |
|---|---|---|---|
| 1 | Test any map of a sphere against an unrelated map at every rotation, and report the rank. A picture of a half-turned globe looks right, and a test built on a near-symmetric feature (two opposite slow provinces) passes | S40RTS without the Condon-Shortley phase: rank 1 falls to 12 and to 23, while the provinces test still passes | C |
| 2 | Integrate geodetic grids on the ellipsoid. A published value with a wide bar does not catch the sphere: 58.14 m lies inside 57.9 ± 0.9 and even closer to the centre. A second grid in another projection does | 0.81 % and 0.77 % low; Greenland's narrow bar (7.33 against 7.42 ± 0.05) also caught it | C |
| 3 | Near sources, read div B by step convergence and not by one number | the true field falls by 16 per halving, a charge does not fall | C |
| 4 | Compare energy drift over equal time and by rms | rms shows the second-order factor of four; a first version on peak swing gave a false failure, as reported. Re-run here, peak to peak also scales by four (0.070, 0.282, 1.136), so peak swing by itself is not the fault | C for the rms scaling, S for the cause of the false failure |
| 5 | Measure a lattice start by the divergence of its displacements, not by counting in cells, and compare the two on the same k band | 0.991 against 1.197 for k 0.9 to 1.4 | C |
| 6 | Before choosing where a control is judged, compute how far apart the two laws are there and require more than the pass tolerance | LCDM and a² are 4.7 % apart at a = 0.4 with a tolerance of 8 %; the run sits nearer the wrong law there (0.996 against 1.045). At a = 1 they are 38 % apart | C |
| 7 | A map calculated from atoms cannot validate those atoms; label it and check registration only. A crystal map carries its own resolution | EMD-3001 cutoff 1.411 Å; the two calculated maps make no resolution claim | C for EMD-3001, L for the labelling |
| 8 | Say how many runs a chosen run came from | best of 8 seeds, 5 within 3 Å, 3 between 8 and 18 Å | C |
| 9 | Under a content policy, allow X_ITE's splat sorter in both places: `worker-src` for the blob and `connect-src` for the fetch it makes. Give `createX3DFromString` a timeout | `GaussianSplats` did not resolve in 30 s under the policy, nor with either directive alone; with both it loaded in 1.1 s, and with no policy in 1.9 s | C |
| 10 | Write `lighting='true'` on `ShadedVolumeStyle`. The field's default is false and the isosurface is drawn flat, with no message | the same sphere volume drawn both ways: 8 distinct colours against 419 | C |
| 11 | Stochastic transparency with accumulation, and additive splats, draw nested shells and star fields without a sort | Lux's code; judged by eye on the pages | L |
| 12 | After a camera jump, drop the accumulated history or the old view ghosts in | reported from the mantle scene, not re-run | L |

New failure modes 631 to 636 in [LOOM-v1.md](LOOM-v1.md).

## Changed from the draft

Two figures of the build session's draft did not survive the re-run. The land correlation was quoted as 0.60 at 180 degrees against 0.20 at 0 for the unphased map; today's code gives 0.563 and 0.277, and those are used. The lattice row compared 1.007 and 1.197, which come from different k bands; both bands are given above. The ice figure of 0.9 % low is 0.81 % like for like; 58.14 m against the 8 km grid's 58.69 m is 0.93 %, which mixes in the 0.12 % between the two grids.

## Not checked

Safari, Firefox, real phones, and the published copies of the pages. The folding replay in another browser (only node, here). The galaxy drift on the GPU in single precision (the CPU twin was run). The 60 arc-second ice integrals from the source tiles. pyQSC itself. Any X_ITE version other than 16.6.0. Whether a hosted artifact's live policy equals the one tested, which is a local copy of its directives.
