# Intent 1: results (28 November 2026)

Plan and scoring rule: `PLAN.md`, pushed before any intent was written. Grammar: `INTENT.md`. Engine X_ITE 16.8.0,
Chromium headless, 640 by 480, three plays of every file. Every number below is read from `results/results.json`
(stated intent, `score.py`) or `results/snapshot.json` (golden picture control, `score_snapshot.py`).

## Scoreboard

| On the 45 new mistakes the frozen court 5 kernel did not prove | Caught |
|---|---|
| Court 5 arm, intent written by each fault's own author (v0 grammar) | 13 |
| **Intent 1, intent written blind from the corrected scene (v1 grammar)** | **43** |
| Control: a golden picture of the corrected scene at 3 s, same engine | 24 |

- **False alarms**: 0 of 96 legal files (76 twins, 20 decoys) failed their stated intent in any of three plays.
- **Flicker**: 0 files changed result between plays. 0 lines not understood. 708 lines in all, at most 8 assertions a
  scene (mean 6.8).
- **By set** (caught of kernel-missed): behaviour 12 of 14, structure and data 8 of 8, look 14 of 14, real mistakes
  rebuilt from public reports 9 of 9. Not caught: a/fault-09 (a nested pointing sensor takes the pointer; the writer
  noted that the grammar cannot sample a lamp while the button is held) and a/fault-12 (a looping path not closed;
  the writer's tolerance of 2.05 m was too wide to see the jump).
- **Kernel or play** on all 69 new mistakes: 67 (kernel 24, play 64).
- Without the one scene the court 5 reader questioned: 42 of 44.

Grade: **Confirmed** for the counts (three plays agree file for file). The forecast in `PLAN.md` was 18 to 28; the
result is far above it, which is why the control below was run before anything was claimed.

## The control: how much of this is a picture of the right answer?

The writers saw the corrected scene, which is the answer key for its fault. A pixel statement written from it can
be a recording of how the right scene looks rather than a statement of purpose. 397 of the 708 lines are about
pixels. So the control asks what a plain golden picture of the twin, with no intent at all, would catch.

- The golden picture catches 24 of the 45. **Every one of those 24 is also caught by stated intent.** Stated
  intent adds 19 that the picture misses.
- By set, the picture catches behaviour 1 of 14, structure and data 6 of 8, look 11 of 14, public reports 6 of 9.
- Of the 19 that only intent catches, 11 are in the behaviour set: they need time, a click or a drag, or a field the
  picture cannot see (a clock's state, a sensor's output). The other 8: a view that only goes wrong when the user
  orbits (c/15, caught by a real drag), a level of detail and a sound placed by a field the picture does not show
  (c/19, c/20), three clock and script faults in the public-report set (s/06, s/07, s/09), a beacon shrunk a
  hundredfold (b/01) and a table drawn in millimetres in a scene so dark that the change stays under the picture's
  threshold (b/12).
- Seven twins (six in the behaviour set) moved between the two shots, so a picture cannot judge them at all; stated
  intent judged all 76 twins steadily.

**Reading (Likely).** In the structure, look and report sets, most of what stated intent caught a golden picture
would also have caught: there the gain over court 5's author-written intent comes from the grammar finally being
able to talk about pixels, not from intent being smarter than a reference image. In the behaviour set stated intent
is what works: 12 of 14 against 1 of 14 for the picture and 3 of 17 for the kernel in court 5.

## What this does and does not show

- It shows that a reader who never saw a mistake can, from the corrected scene and one sentence of purpose, write
  at most eight testable claims that hold on every legal file and fail on 43 of 45 mistakes the rules miss, with no
  flicker.
- It does **not** show that an author can do this for their own scene. In real work the author has the scene with
  the mistake in it, not the corrected twin. A claim written while looking at the right answer is a regression
  test, and this run measures regression-test power. The fair next test gives the writer the faulty scene and the
  sentence of purpose, and asks for claims that hold on what was meant.
- One engine, one view size, one model family for authors and writers. Court 5's material is now seen by the
  editor (not by the writers).

## Departures from the plan

1. Writers for sets a and s stopped at a usage limit after writing every file and before their last check runs.
   Their files were used as they stood; nobody edited them. In a check before the scored plays one set-a twin
   failed one line; it held in all three scored plays, so by the rule it is not a false alarm. Recorded here
   because it is flicker outside the scored plays.
2. The golden picture control was not in `PLAN.md`. It was added after the plays and before any snapshot, with
   its rule pushed first (commit `7a70ce5`). Its first run was void: the snapshot server sent X_ITE's stylesheet
   with the wrong type and nothing drew (uniform background in every shot). Fixed by copying play.mjs's types;
   only the second run is reported.
3. One set-b writer's shell printed a truncated list of other tasks' output, including five fault file names and
   two scene names from another set, with no scene content. Set b's catches (8 of 8) are reported as they are;
   the writer's files show no sign of it (they are pixel and count claims about the twins).

## Files

`intent/set-*/` the 96 intent files as written; `results/play-{1,2,3}.json` the plays; `results/results.json` the
score; `results/snapshot.json` the control; `WRITER-BRIEF.txt` what each writer was told.
