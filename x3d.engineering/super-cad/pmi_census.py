"""Do tolerances survive the trip? Every NIST test part goes STEP -> X3D -> STEP, and both ends are read by a text reader
that shares no code with the CAD kernel.

    python pmi_census.py FOLDER_WITH_STEP_FILES       writes results/pmi.json

The parts are NIST's own test cases for tolerances in 3D files, free to use. A folder with them:
github.com/pzfreo/dw-examples, steps/nist. NIST asks that its name is not read as an endorsement of anything here.
"""
import json
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def on_the_part(rows):
    """Rules that point at the solid, or at all of it. The rest hang on centre lines and helper sheets beside the part."""
    out = []
    for r in rows:
        on = r["on"]
        if on and isinstance(on[0], list):              # both ends of a distance, in whichever order
            on = sorted(sum(on, []))
        if on or r.get("whole") or r["what"] == "datum":
            out.append({**r, "on": on})
    return out


def same(a, b):
    """Two bags of rules, matched one to one. A face that came back as a NURBS matches any kind of face, and is counted."""
    left, blurred = list((b - a).elements()), 0
    lost = []
    for row in (a - b).elements():
        x = dict(row)
        for other in left:
            y = dict(other)
            if {k: v for k, v in x.items() if k != "on"} == {k: v for k, v in y.items() if k != "on"} and len(x["on"]) == len(y["on"]):
                known = Counter(f for f in y["on"] if f != ("nurbs",))
                if not known - Counter(x["on"]):
                    left.remove(other)
                    blurred += 1
                    break
        else:
            lost.append(row)
    return lost, left, blurred


def trip(path):
    from supercad import tolerance
    from supercad.p21 import File, tally
    out = {"file": path.name}
    with tempfile.TemporaryDirectory() as d:
        there = tolerance.step_to_x3d(path, f"{d}/a.x3d")
        tolerance.x3d_to_step(f"{d}/a.x3d", f"{d}/b.step")
        a, b = File(path), File(f"{d}/b.step")
        out["x3d_bytes"] = Path(f"{d}/a.x3d").stat().st_size
    out |= {"kernel_dropped_and_the_text_gave_back": there["mended_from_the_text"], "limits_the_kernel_misread": there.get("limits_put_right", 0), "drawn_notes_not_carried": there["pictures"]}
    for k in ("dimensions", "geometric", "datums"):
        rows = getattr(a, k)()
        mine = on_the_part(rows)
        lost, extra, blurred = same(tally(mine), tally(on_the_part(getattr(b, k)())))
        out[k] = {"in_the_file": len(rows), "on_the_part": len(mine), "lost": len(lost), "extra": len(extra), "same_face_now_nurbs": blurred}
        if lost or extra:
            out[k]["details"] = [str(x)[:300] for x in lost[:3]] + ["+ " + str(x)[:300] for x in extra[:3]]
    return out


def quiet(path):
    import os
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)         # the kernel prints a page per file
    try:
        return trip(path)
    except Exception as e:
        return {"file": path.name, "failed": f"{type(e).__name__}: {e}"[:200]}


if __name__ == "__main__":
    files = sorted(Path(sys.argv[1]).glob("*.st*p"), key=lambda p: -p.stat().st_size)
    with ProcessPoolExecutor(4) as pool:
        rows = sorted(pool.map(quiet, files), key=lambda r: r["file"])
    good = [r for r in rows if "failed" not in r]
    total = {
        w: sum(r[k][w] for r in good for k in ("dimensions", "geometric", "datums")) for w in ("in_the_file", "on_the_part", "lost", "extra", "same_face_now_nurbs")}
    total |= {"files": len(rows), "failed": len(rows) - len(good), "limits_the_kernel_misread": sum(r["limits_the_kernel_misread"] for r in good), "kernel_dropped_and_the_text_gave_back": sum(r["kernel_dropped_and_the_text_gave_back"] for r in good)}
    (HERE / "results" / "pmi.json").write_text(json.dumps({"total": total, "files": rows}, indent=1) + "\n")
    for r in rows:
        print(r["file"][:20], r.get("failed") or " ".join(f"{k} {r[k]['on_the_part']}/{r[k]['in_the_file']} lost {r[k]['lost']} extra {r[k]['extra']} blur {r[k]['same_face_now_nurbs']};" for k in ("dimensions", "geometric", "datums")))
    print(json.dumps(total))
