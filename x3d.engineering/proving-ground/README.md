# proving-ground: nine ways to know a simulation is right

Nine physics and engineering scenes in X3D. Each file carries its own exam: what to measure, what must come out, how close, and why we believe it. Any engine can open the file and sit the exam. So can the motion recorded in the file, for example after a trip through Blender.

**Study models, not for construction.** No licensed engineer has reviewed them.

Read [GUIDE.md](GUIDE.md) for the nine ways, the findings and what to build next. This page is about running it.

## Run it

```sh
pip install -r requirements.txt
python -m exam scenes/*.x3d --engine replay          # is the recorded motion right? a few seconds
python -m exam scenes/wrench.x3d                     # MuJoCo sits the exam
python -m exam scenes/crane.x3d --engine rapier      # or mujoco-euler, mujoco-rk4, kamino, bullet
python -m pytest tests -q                            # about 15 seconds
```

`tower`, `bridge`, `flood` and `throw-arm` are recorded only: no rigid body engine can answer them, so use `--engine replay` there.

The longer work:

```sh
python prove.py exams --blender PYTHON_WITH_BPY      # every engine, every rigid scene, writes results/exams.json
python prove.py maths                                # bounds, convergence, chances, energy, writes results/maths.json
python prove.py faults                               # nine planted faults, all must be caught, writes results/faults.json
python prove.py table                                # the engine table as Markdown
python build.py                                      # make every scene again
X3D_BLENDER_IO=~/x3d-blender-io PYTHON_WITH_BPY blender_trip.py copies scenes/wrench.x3d
python -m exam copies/wrench.x3d --engine replay     # and is it still right after Blender?
```

## Put an exam in your own scene

Inside the `RigidBodyCollection` (or a `WorldInfo`, if no rigid body engine is involved):

```xml
<MetadataSet containerField="metadata" name="exam" reference="x3d-exam/1">
  <MetadataDouble containerField="value" name="step" reference="s" value="0.001"/>
  <MetadataDouble containerField="value" name="seconds" reference="s" value="12.0"/>
  <MetadataSet containerField="value" name="time between flips" reference="question">
    <MetadataString containerField="value" name="probe" value='"flips" "wrench" "y" "1"'/>
    <MetadataDouble containerField="value" name="expected" reference="s" value="4.0745"/>
    <MetadataDouble containerField="value" name="tolerance" reference="s" value="0.0407"/>
    <MetadataString containerField="value" name="rule" value='"within"'/>
    <MetadataString containerField="value" name="formula" value='"T = 2 K(m) / n"'/>
    <MetadataString containerField="value" name="source" value='"Landau and Lifshitz"'/>
  </MetadataSet>
</MetadataSet>
```

`rule` is `within`, `below` or `above`. The probes are in [exam/probes.py](exam/probes.py): `passes`, `tips`, `pace`, `pace_ratio`, `flips`, `moved`, `sway`, `near`, `beat` for bodies, `runs` and `holds` for surfaces. Everything is standard X3D 4.0, so viewers that know nothing about exams still play the scene.

## Files

| | |
|---|---|
| `exam/` | Writes and reads the X3D files, runs the engines, asks the questions, marks the answers |
| `stations/` | The nine experiments, each with its own maths |
| `scenes/` | Eleven X3D files and a 1:100 STL of the bridge |
| `results/` | Every measured number. `null` means it was not measured or never happened |
| `film/` | How the film was made. `plan.py` holds every caption |
| `blender_sit.py`, `blender_trip.py` | Blender's own rigid bodies sit an exam; a file goes through Blender and back |
