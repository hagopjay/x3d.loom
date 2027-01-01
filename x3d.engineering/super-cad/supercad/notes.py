"""The tolerance rules of a scene, written in 3D beside the parts they belong to.

Nothing is drawn by hand: every word comes from the rules on the faces. The notes hang on one viewpoint. Going to it stops
the machine, sets it to rest, pulls the parts apart and shows the notes; leaving it puts everything back. Only standard X3D
nodes do this (Switch, BooleanFilter, IntegerTrigger, ScalarInterpolator), so any X3D 4 viewer with those can show them."""
import json
import re
import xml.etree.ElementTree as ET

import numpy as np
from nanocct.BRepAdaptor import BRepAdaptor_Surface
from nanocct.gp import gp_Pnt, gp_Vec
from nanocct.TopAbs import TopAbs_REVERSED

from . import exact, tolerance

INK, BLAME = "0.08 0.09 0.11", "0.76 0.16 0.08"
WORDS = {"ProfileOfSurface": "within {z:g} mm", "Position": "its centre within {z:g} mm"}


def lines(rules, find):
    """What the rules of one part say, in words, one short line each. Rules of the same size on twin faces are said once."""
    out = []
    for r in rules:
        if r.rule == "dimension" and r.allowed:
            lo, hi = r.allowed
            size = f"{_inside(find(r.faces[0]))} Ø{r.nominal:g}" if r.kind.endswith("Diameter") else f"across flats {r.nominal:g}"
            say = f"{size} ± {hi:g}" if abs(lo + hi) < 1e-9 else f"{size}, down to {r.nominal + lo:g}" if hi == 0 else f"{size} +{hi:g} −{-lo:g}"
        elif r.rule == "geometric" and r.faces == [tolerance.WHOLE]:
            say = f"other faces within {r.zone:g} mm"
        elif r.rule == "geometric" and r.id.startswith("Teeth"):
            say = f"teeth within {r.zone:g} mm"
        elif r.rule == "geometric" and r.kind in WORDS:
            say = WORDS[r.kind].format(z=r.zone)
        else:
            continue
        if say not in out:
            out.append(say)
    return sorted(out, key=lambda s: s.startswith("other"))


def _inside(face):
    """On a shaft the outward directions spread as one goes round, in a hole they close in."""
    s = BRepAdaptor_Surface(exact.as_face(face))
    u, v = (s.FirstUParameter(), s.LastUParameter()), (s.FirstVParameter(), s.LastVParameter())
    spread = 0.0
    for a, b in ((0.3, 0.45), (0.45, 0.6)):
        for d in ((1, 0), (0, 1)):
            n = [_normal(s, u[0] + (u[1] - u[0]) * (t if d[0] else 0.5), v[0] + (v[1] - v[0]) * (t if d[1] else 0.5)) for t in (a, b)]
            spread += float((n[1][0] - n[0][0]) @ (n[1][1] - n[0][1]))
    return "hole" if (spread < 0) != (face.Orientation() == TopAbs_REVERSED) else "shaft"


def _normal(s, u, v):
    p, d1, d2 = gp_Pnt(), gp_Vec(), gp_Vec()
    s.D1(u, v, p, d1, d2)
    n = d1.Crossed(d2)
    n.Normalize()
    return np.array([p.X(), p.Y(), p.Z()]), np.array([n.X(), n.Y(), n.Z()])


def _points(face):
    """Points spread over one face, in the part's own millimetres."""
    from build123d import Face
    f = Face(face)
    v, _ = f.tessellate(0.2, 0.3)
    return np.array([(p.X, p.Y, p.Z) for p in v])


def add(scene, millimetres, shapes, lift, eye, twins=re.compile(r"[1-9]\d*$"), names=None):
    """Adds the notes to `scene`. `lift` is how far each part rises (mm); `eye` the direction from the machine to the camera,
    in part coordinates. `millimetres` is the Transform that holds the assembly. Returns the ROUTEs to append."""
    E = ET.SubElement
    eye = np.array(eye, float) / np.linalg.norm(eye)
    right = np.cross((0, 0, 1), eye)
    right /= np.linalg.norm(right)
    todo = []
    for part in millimetres.iter("CADPart"):
        n = part.get("name")
        rules = tolerance.read_rules(part)
        if twins.search(n) or not rules:
            continue
        find = tolerance.Names(shapes[n], n).find
        size = next((r for r in rules if r.rule == "dimension" and r.id.startswith("Seat")), None) or next((r for r in rules if r.rule == "dimension"), None)
        todo.append((n, lines(rules, find), _points(find(size.faces[0])) if size else np.zeros((1, 3))))
    # notes to the left and the right by turns, going up, never closer than the text is tall
    todo.sort(key=lambda t: t[2][:, 2].mean() + lift[t[0]])
    switch = E(millimetres, "Switch", DEF="Notes", whichChoice="-1")
    group = E(switch, "Group", DEF="AllNotes")
    wires, top = [], {1: -1e9, -1: -1e9}
    ink = None
    for k, (n, said, pts) in enumerate(todo):
        side = 1 if k % 2 else -1
        rise, step = lift[n], 5.6
        tall = step * (len(said) + 1)
        want = pts[:, 2].mean() + rise
        z = max(want + tall / 2, top[side] + tall + 6)          # height of the first line, pulled apart
        top[side] = z
        at = pts[np.argmax(pts @ (right * side) * 1.0 + pts @ eye * 0.6)]
        t = E(group, "Transform", DEF=f"Note_{n}")
        spot = right * side * 84 + np.array([0, 0, z - rise])
        elbow = right * side * 80 + np.array([0, 0, z - rise - 1.5])
        s = E(t, "Shape")
        a = E(s, "Appearance", **({"USE": "NoteInk"} if ink else {"DEF": "NoteInk"}))
        if not ink:
            E(a, "UnlitMaterial", emissiveColor=INK)
            E(a, "LineProperties", linewidthScaleFactor="1.5")
        ls = E(s, "IndexedLineSet", coordIndex="0 1 -1")
        E(ls, "Coordinate", point=exact.nums((*at, *elbow)))
        p = E(t, "Transform", translation=exact.nums(spot))
        b = E(p, "Billboard", axisOfRotation="0 0 0")
        for i, (text, style, size_) in enumerate(((said_name(n, names), "BOLD", 6), (said, "PLAIN", 4.6))):
            q = E(b, "Transform", translation=f"0 {-step * i:g} 0")
            sh = E(q, "Shape")
            E(sh, "Appearance", USE="NoteInk")
            tx = E(sh, "Text", solid="false", string=" ".join(json.dumps(x, ensure_ascii=False) for x in (text if isinstance(text, list) else [text])))
            E(tx, "FontStyle", family='"SANS"', style=style, size=str(size_), spacing="1.2", justify='"BEGIN" "FIRST"' if side > 0 else '"END" "FIRST"')
        ink = True
        if rise:
            wires.append((f"Lift_{n}", "value_changed", f"Note_{n}", "set_translation"))
    # one viewpoint works everything
    E(scene, "BooleanFilter", DEF="NotesOn")
    E(scene, "BooleanFilter", DEF="NotesOff")                # some viewers let a TimeTrigger fire on FALSE, so it only ever hears TRUE
    E(scene, "IntegerTrigger", DEF="ShowNotes", integerKey="0")
    E(scene, "IntegerTrigger", DEF="HideNotes", integerKey="-1")
    E(scene, "TimeSensor", DEF="Open", cycleInterval="2.5")
    E(scene, "TimeSensor", DEF="Close", cycleInterval="2.5")
    E(scene, "TimeTrigger", DEF="OpenNow")
    E(scene, "TimeTrigger", DEF="CloseNow")
    E(scene, "ScalarInterpolator", DEF="Rising", key="0 1", keyValue="0 0.25")
    E(scene, "ScalarInterpolator", DEF="Sinking", key="0 1", keyValue="0.75 1")
    E(scene, "ScalarInterpolator", DEF="AtRest", key="0 1", keyValue="0 0")
    wires += [("ReadRules", "isBound", "NotesOn", "set_boolean"),
              ("NotesOn", "inputTrue", "ShowNotes", "set_boolean"), ("NotesOff", "inputTrue", "HideNotes", "set_boolean"),
              ("ShowNotes", "triggerValue", "Notes", "set_whichChoice"), ("HideNotes", "triggerValue", "Notes", "set_whichChoice"),
              ("NotesOn", "inputTrue", "OpenNow", "set_boolean"), ("NotesOn", "inputNegate", "NotesOff", "set_boolean"), ("NotesOff", "inputTrue", "CloseNow", "set_boolean"),
              ("OpenNow", "triggerTime", "Open", "set_startTime"), ("CloseNow", "triggerTime", "Close", "set_startTime"),
              ("NotesOn", "inputNegate", "Crank", "set_enabled"),
              ("Open", "fraction_changed", "Rising", "set_fraction"), ("Close", "fraction_changed", "Sinking", "set_fraction"),
              ("Open", "fraction_changed", "AtRest", "set_fraction")]
    wires += [("AtRest", "value_changed", t, "set_fraction") for t in ("TurnInput", "TurnOutput", "TurnPlanet")]
    wires += [(a, "value_changed", f"Lift_{n}", "set_fraction") for a in ("Rising", "Sinking") for n, z in lift.items() if z]
    return [dict(fromNode=a, fromField=b, toNode=c, toField=d) for a, b, c, d in wires]


def said_name(n, names):
    return (names or {}).get(n, re.sub(r"0$", " (each)", n)).capitalize()
