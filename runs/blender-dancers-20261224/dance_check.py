#!/usr/bin/env python3
"""Will the people in this X3D file dance? Checks what the schema cannot see about HAnimMotion.

    python3 dance_check.py FILE.x3d [--out result.json]     the file, then three broken copies that must fail
    python3 dance_check.py FILE.x3d --no-controls           the file alone

For every HAnimHumanoid with a motion: the channels name as many groups as there are joints; the values fill whole
frames, and endFrame, where given, is the last; each joint it moves is in the humanoid; the rotation values are too large to be
radians (one that never passes 2 pi reads like radians: X_ITE and BVH count in degrees); and no two humanoids share
one HAnimMotion by USE, which X_ITE 16.9.3 plays on one of them only. Python's standard library, no network.
"""
import argparse
import json
import math
import re
import sys
import xml.etree.ElementTree as ET


def check(root):
    """(counts, failures) of one parsed file."""
    defs = {e.get("DEF"): e for e in root.iter() if e.get("DEF")}
    people = [h for h in root.iter("HAnimHumanoid") if h.get("USE") is None]
    failures, worn, frames, quiet = [], {}, 0, 0
    for person in people:
        name = person.get("DEF") or person.get("name")
        joints = {j.get("name") for j in person.iter("HAnimJoint") if j.get("USE") is None}
        motions = person.findall("HAnimMotion")
        quiet += not motions
        for node in motions:
            motion = defs.get(node.get("USE"), node)
            worn.setdefault(id(motion), []).append(name)
            groups, tokens = [], (motion.get("channels") or "").replace(",", " ").split()
            while tokens:
                count = int(tokens.pop(0))
                groups.append(tokens[:count])
                tokens = tokens[count:]
            named = (motion.get("joints") or "").replace(",", " ").split()
            values = [float(v) for v in (motion.get("values") or "").replace(",", " ").split()]
            width = sum(map(len, groups))
            if len(groups) != len(named):
                failures.append(["channels", name, f"{len(groups)} channel groups for {len(named)} joints"])
            if not width or len(values) % width:
                failures.append(["values", name, f"{len(values)} values do not fill frames of {width}"])
                continue
            count = len(values) // width
            frames += count
            if motion.get("endFrame") is not None and int(motion.get("endFrame")) != count - 1:
                failures.append(["endFrame", name, f"endFrame {motion.get('endFrame')} of {count} frames"])
            lost = [j for j in named if j not in joints and j != "IGNORED"]
            if lost:
                failures.append(["joints", name, f"not in the humanoid: {' '.join(lost[:3])}"])
            turning = [i for i, c in enumerate(c for g in groups for c in g) if c.endswith("rotation")]
            most = max((abs(values[f * width + i]) for f in range(count) for i in turning), default=0.0)
            if 0.0 < most <= 2.0 * math.pi:
                failures.append(["degrees", name, f"no rotation value passes {most:.2f}: radians?"])
    failures += [["shared", names[0], f"one motion on {len(names)} humanoids"] for names in worn.values() if len(names) > 1]
    return {"people": len(people), "without_motion": quiet, "motions": len(worn), "frames": frames}, failures


def controls(text):
    """Three broken copies of the file, and the failure each must raise."""
    def radians(match):
        return 'values="' + " ".join(f"{float(v) * math.pi / 180:.4f}" for v in match[1].split()) + '"'
    yield "degrees", re.sub(r'(?<=\s)values="([^"]*)"', radians, text)
    yield "values", re.sub(r'(?<=\s)values="\S+ ', 'values="', text, count=1)
    found = [m for m in re.finditer(r"<HAnimMotion\b[^>]*/>", text)]
    if len(found) > 1:
        name = re.search(r'DEF="([^"]+)"', found[0][0])[1]
        yield "shared", (text[:found[1].start()] + f'<HAnimMotion USE="{name}" containerField="motions"/>'
                         + text[found[1].end():])


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("file")
    parser.add_argument("--out")
    parser.add_argument("--no-controls", action="store_true")
    options = parser.parse_args()
    text = open(options.file, encoding="utf-8").read()
    counts, failures = check(ET.fromstring(text.encode("utf-8")))
    result = {**counts, "failures": failures, "pass": not failures and counts["motions"] > 0}
    if not options.no_controls:
        result["controls"] = {}
        for expected, broken in controls(text):
            raised = {kind for kind, *_ in check(ET.fromstring(broken.encode("utf-8")))[1]}
            result["controls"][expected] = "fails, as it must" if expected in raised else "NOT CAUGHT"
        result["pass"] = result["pass"] and "NOT CAUGHT" not in result["controls"].values()
    print(json.dumps(result, indent=1))
    if options.out:
        with open(options.out, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=1)
            handle.write("\n")
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
