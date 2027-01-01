"""Tolerances that travel: how wrong each face may be, written on the X3D face it belongs to, to and from STEP AP242.

    python -m supercad.tolerance part.step part.x3d        and back:  python -m supercad.tolerance part.x3d part.step

A part's rules sit in its `cadPart` metadata, in a set called `tolerances`, one inner set per rule. Every rule names the
CADFaces it governs, and every CADFace names the rules that govern it, so a reader can start from either end.

  dimension   a size (diameter, radius, thickness) or a distance or angle between two groups of faces
  geometric   flatness, position, profile and their family: a zone the real surface must stay inside
  datum       the face a measurement starts from, with its letter

`allowed` holds two numbers in millimetres (or degrees): how far below and how far above nominal the part may be.
The names of kinds and marks are STEP's own (through OpenCASCADE's list), so nothing is lost in translation: whatever
word the kernel knows has one spelling here.
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

import nanocct.XCAFDimTolObjects as D
import nanocct.XCAFDoc as X
from nanocct.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
from nanocct.BRepTools import BRepTools
from nanocct.IFSelect import IFSelect_RetDone
from nanocct.Interface import Interface_Static
from nanocct.NCollection import NCollection_HArray1__double as Reals
from nanocct.NCollection import NCollection_Sequence__TDF_Label as Labels
from nanocct.Quantity import Quantity_Color, Quantity_TypeOfColor
from nanocct.ShapeUpgrade import ShapeUpgrade_RemoveLocations
from nanocct.STEPCAFControl import STEPCAFControl_Reader, STEPCAFControl_Writer
from nanocct.TCollection import TCollection_ExtendedString, TCollection_HAsciiString
from nanocct.TDataStd import TDataStd_Name
from nanocct.TDocStd import TDocStd_Document
from nanocct.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_SOLID, TopAbs_VERTEX

from . import exact
from .p21 import File

WHOLE = "WholePart"                                  # a rule for every face that has none of its own


def _words(prefix):
    """STEP's vocabulary for one subject, as CamelCase words. {word: value} and {value: word}."""
    full = f"XCAFDimTolObjects_{prefix}_"
    there = {n[len(full):].replace("_", ""): getattr(D, n) for n in dir(D) if n.startswith(full)}
    return there, {v: k for k, v in there.items()}


DIM, DIM_ = _words("DimensionType")
DIM_MOD, DIM_MOD_ = _words("DimensionModif")
QUAL, QUAL_ = _words("DimensionQualifier")
ANG, ANG_ = _words("AngularQualifier")
VAR, VAR_ = _words("DimensionFormVariance")
GRADE, GRADE_ = _words("DimensionGrade")
GEO, GEO_ = _words("GeomToleranceType")
GEO_MOD, GEO_MOD_ = _words("GeomToleranceModif")
ZONE, ZONE_ = _words("GeomToleranceTypeValue")
MAT, MAT_ = _words("GeomToleranceMatReqModif")
ZMOD, ZMOD_ = _words("GeomToleranceZoneModif")
DAT_MOD, DAT_MOD_ = _words("DatumSingleModif")
DAT_VAL, DAT_VAL_ = _words("DatumModifWithValue")
TARGET, TARGET_ = _words("DatumTargetType")


@dataclass
class Rule:
    """One statement about how wrong a part may be. Lengths in mm, angles in degrees."""
    id: str
    rule: str                                        # dimension, geometric or datum
    kind: str                                        # STEP's word: SizeDiameter, Position, ...
    faces: list = field(default_factory=list)        # CADFace names; `edge 12` and `corner 3` use the numbers in cadFace
    otherFaces: list = field(default_factory=list)   # the far end of a distance or an angle
    nominal: float | None = None
    allowed: list | None = None                      # [below, above]; below is a negative number
    limits: list | None = None                       # [smallest, largest], for a size given as two limits
    fit: str | None = None                           # an ISO 286 class such as H7
    zone: float | None = None                        # width of a geometric tolerance's zone
    zoneShape: str | None = None                     # Diameter or SphericalDiameter; a slab when missing
    zoneChange: str | None = None                    # Projected, Runout ...
    zoneChangeBy: float | None = None
    material: str | None = None                      # M or L: the zone grows as the feature moves off that size
    greatestZone: float | None = None
    datums: list = field(default_factory=list)       # in order of priority: `A`, or `B MaximumMaterialRequirement`
    marks: list = field(default_factory=list)        # the other symbols in the box
    qualifier: str | None = None
    letter: str | None = None                        # a datum's own
    target: str | None = None                        # a datum target: Point, Line, Rectangle, Circle or Area
    targetNumber: float | None = None
    targetFrame: list | None = None                  # where the target sits: point, normal, x direction
    targetSize: list | None = None
    decimals: list | None = None
    note: str | None = None

    def says(self):
        """The rule as a drawing would show it."""
        n = lambda v: f"{v:.4f}".rstrip("0").rstrip(".") if v is not None else ""
        if self.rule == "datum":
            return f"datum {self.letter}"
        if self.rule == "geometric":
            return " | ".join([SYMBOL.get(self.kind, self.kind), ("\u2300" if self.zoneShape == "Diameter" else "") + n(self.zone)
                               + (f" ({self.material})" if self.material else ""), *[d.split()[0] for d in self.datums]])
        head = "\u2300" if "Diameter" in self.kind else "R" if "Radius" in self.kind else ""
        tail = "\u00b0" if "Angular" in self.kind else ""
        if self.limits:
            return f"{head}{n(self.limits[0])}\u2013{n(self.limits[1])}{tail}"
        body = f"{head}{n(self.nominal)}{tail}"
        if self.fit:
            return f"{body} {self.fit}"
        if self.allowed:
            lo, hi = self.allowed
            return f"{body} \u00b1{n(hi)}{tail}" if abs(lo + hi) < 1e-9 else f"{body} +{n(hi)}/\u2212{n(-lo)}{tail}"
        return body


SYMBOL = {"Position": "\u2316", "Flatness": "\u23e5", "Perpendicularity": "\u27c2", "Parallelism": "\u2225", "Angularity": "\u2220",
          "Cylindricity": "\u232d", "CircularityOrRoundness": "\u25cb", "Straightness": "\u23e4", "ProfileOfSurface": "\u2313",
          "ProfileOfLine": "\u2312", "CircularRunout": "\u2197", "TotalRunout": "\u2330", "Concentricity": "\u25ce",
          "Coaxiality": "\u25ce", "Symmetry": "\u232f"}


# ---------------------------------------------------------------- rules <-> X3D
def _camel(word):
    return re.sub(r"[^A-Za-z0-9]", "", word)


def write_rules(part, rules):
    """Hang rules on a CADPart. Replaces the ones it had."""
    meta = next(m for m in part.findall("MetadataSet") if m.get("name") == "cadPart")
    for old in [m for m in meta if m.get("name") == "tolerances"]:
        meta.remove(old)
    faces = {f.get("DEF"): f for f in part.findall("CADFace")}
    for f in faces.values():
        s = f.find("MetadataSet")
        for old in [m for m in s if m.get("name") == "toleranceRules"]:
            s.remove(old)
    if not rules:
        return part
    top = ET.SubElement(meta, "MetadataSet", containerField="value", name="tolerances", reference="super-cad/1")
    on = {}
    for r in rules:
        s = ET.SubElement(top, "MetadataSet", containerField="value", name=r.id, reference="super-cad/1")
        for k, v in asdict(r).items():
            if k == "id" or v is None or v == []:
                continue
            if isinstance(v, str) or isinstance(v, list) and isinstance(v[0], str):
                words = [v] if isinstance(v, str) else v
                ET.SubElement(s, "MetadataString", containerField="value", name=k, value=" ".join(json.dumps(w, ensure_ascii=False) for w in words))
            else:
                ET.SubElement(s, "MetadataDouble", containerField="value", name=k, value=exact.nums(v if isinstance(v, list) else [v]))
        ET.SubElement(s, "MetadataString", containerField="value", name="says", value=json.dumps(r.says(), ensure_ascii=False))
        for f in r.faces + r.otherFaces:
            if f in faces:
                on.setdefault(f, []).append(r.id)
    general = [r.id for r in rules if r.faces == [WHOLE]]
    for name, f in faces.items():
        ids = on.get(name) or general
        if ids:
            ET.SubElement(f.find("MetadataSet"), "MetadataString", containerField="value", name="toleranceRules", value=" ".join(json.dumps(i) for i in ids))
    return part


def _strings(text):
    return [json.loads(s) for s in re.findall(r'"(?:[^"\\]|\\.)*"', text)] or [text]


def read_rules(part) -> list[Rule]:
    """The rules on a CADPart, as they were written."""
    meta = next((m for m in part.findall("MetadataSet") if m.get("name") == "cadPart"), None)
    top = next((m for m in (meta if meta is not None else []) if m.get("name") == "tolerances"), None)
    out = []
    many = {"faces", "otherFaces", "allowed", "limits", "datums", "marks", "targetFrame", "targetSize", "decimals"}
    for s in (top if top is not None else []):
        got = {}
        for m in s:
            k = m.get("name")
            if k == "says":
                continue
            v = _strings(m.get("value")) if m.tag == "MetadataString" else [float(x) for x in m.get("value").split()]
            got[k] = v if k in many else v[0]
        out.append(Rule(id=s.get("name"), **got))
    return out


# ---------------------------------------------------------------- the kernel's document
def _attr(label, cls):
    ok, a = label.FindAttribute(cls.GetID_s())
    return a if ok else None


def _seq(s):
    return [s.Value(i) for i in range(1, s.Length() + 1)]


def _text(h):
    return h.ToCString() if h is not None else ""


def _frame(ax):
    p, z, x = ax.Location(), ax.Direction(), ax.XDirection()
    return [p.X(), p.Y(), p.Z(), z.X(), z.Y(), z.Z(), x.X(), x.Y(), x.Z()]


def _unframe(v):
    from nanocct.gp import gp_Ax2, gp_Dir, gp_Pnt
    return gp_Ax2(gp_Pnt(*v[:3]), gp_Dir(*v[3:6]), gp_Dir(*v[6:9]))


def _document():
    return TDocStd_Document(TCollection_ExtendedString("XmlXCAF"))


class Names:
    """The X3D name of any face, edge or corner of a solid, and the way back."""

    def __init__(self, shape, prefix):
        self.shape, self.prefix = shape, prefix
        self.faces = exact.explore(shape, TopAbs_FACE)
        self.at = {}
        for i, f in enumerate(self.faces):
            self.at.setdefault(hash(f), []).append((f, f"{prefix}_f{i}"))
        # edges and corners carry the numbers that `exact` gives them after the solid is turned into NURBS
        BRepTools.Clean_s(shape)                     # the conversion crashes on some solids that still carry a drawing mesh
        conv = BRepBuilderAPI_NurbsConvert(shape, True)
        edge, corner = exact.Ids(), exact.Ids()
        self.back = {}
        exact.number(conv.Shape(), edge, corner)
        for what, ids, word in ((TopAbs_EDGE, edge, "edge"), (TopAbs_VERTEX, corner, "corner")):
            for s in exact.explore(shape, what):
                n = ids(conv.ModifiedShape(s))
                self.at.setdefault(hash(s), []).append((s, f"{word} {n}"))
                self.back[f"{word} {n}"] = s

    def __call__(self, sub):
        """Names of a sub-shape. A group of faces gives several."""
        for other, name in self.at.get(hash(sub), []):
            if other.IsSame(sub):
                return [name]
        got = []
        for what in (TopAbs_FACE, TopAbs_EDGE, TopAbs_VERTEX):
            for s in exact.explore(sub, what):
                if not s.IsSame(sub):
                    got += self(s)
            if got:
                return got
        return got

    def find(self, name):
        if name.startswith(self.prefix + "_f"):
            return self.faces[int(name[len(self.prefix) + 2:])]
        return self.back.get(name)


def read_step(path):
    """[(name, solid, rules)] and a receipt. Rules the kernel passes over are picked up from the file's own text."""
    doc = _document()
    r = STEPCAFControl_Reader()
    r.SetGDTMode(True)
    r.SetNameMode(True)
    if r.ReadFile(str(path)) != IFSelect_RetDone or not r.Transfer(doc):
        raise ValueError(f"cannot read {path}")
    tool, st = X.XCAFDoc_DocumentTool.DimTolTool_s(doc.Main()), X.XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    top = Labels()
    st.GetFreeShapes(top)
    parts = []
    for lab in _seq(top):
        shape = X.XCAFDoc_ShapeTool.GetShape_s(lab)
        ok, name = lab.FindAttribute(TDataStd_Name.GetID_s())
        name = _camel(name.Get().ToExtString()) if ok else ""
        solids = exact.explore(shape, TopAbs_SOLID)
        for k, s in enumerate(solids):
            n = (name or "part") + (str(k) if len(solids) > 1 else "")
            parts.append((n if n[0].isalpha() else "p" + n, s, []))
    names = [Names(s, n) for n, s, _ in parts]
    receipt = {"dimensions": 0, "geometric": 0, "datums": 0, "pictures": 0, "without_a_face": 0, "whole_part": 0}

    def where(labels):
        out, home = [], None
        for lab in _seq(labels):
            sub = X.XCAFDoc_ShapeTool.GetShape_s(lab)
            for i, nm in enumerate(names):
                got = nm(sub)
                if got:
                    out += got
                    home = i if home is None else home
                    break
        return list(dict.fromkeys(out)), home

    def refs(lab):
        a, b = Labels(), Labels()
        X.XCAFDoc_DimTolTool.GetRefShapeLabel_s(lab, a, b)
        (f, i), (g, j) = where(a), where(b)
        return f, g, i if i is not None else j

    def keep(home, rule):
        if home is None:
            receipt["without_a_face"] += 1
            home = 0
        parts[home][2].append(rule)

    seen = {}
    labs = Labels()
    tool.GetDatumLabels(labs)
    marks = {}
    for lab in _seq(labs):
        o = _attr(lab, X.XCAFDoc_Datum).GetObject()
        f, _, home = refs(lab)
        target = o.IsDatumTarget()
        letter = _text(o.GetName())
        key = (home, letter, target, o.GetDatumTargetNumber() if target else 0)
        mods = [DAT_MOD_[m] for m in _seq(o.GetModifiers())]
        how, by = o.GetModifierWithValue()
        if DAT_VAL_[how] != "None":
            mods.append(f"{DAT_VAL_[how]}={by!r}")
        marks[hash(lab)] = marks.get(hash(lab), []) + [(lab, " ".join([letter, *mods]))]
        if key not in seen and (f or target):
            seen[key] = True
            receipt["datums"] += 1
            rule = Rule(f"Datum{_camel(letter)}{int(key[3]) if target else ''}", "datum", "DatumTarget" if target else "DatumFeature", f, letter=letter)
            if target:
                rule.target, rule.targetNumber = TARGET_[o.GetDatumTargetType()], float(o.GetDatumTargetNumber())
                if o.HasDatumTargetParams():
                    rule.targetFrame = _frame(o.GetDatumTargetAxis())
                    rule.targetSize = [o.GetDatumTargetLength(), o.GetDatumTargetWidth()]
            keep(home, rule)
    tool.GetDimensionLabels(labs)
    for lab in _seq(labs):
        o = _attr(lab, X.XCAFDoc_Dimension).GetObject()
        kind = DIM_[o.GetType()]
        v = o.GetValues()
        if kind in ("DimensionPresentation", "CommonLabel") or v is None:
            receipt["pictures"] += 1
            continue
        receipt["dimensions"] += 1
        f, g, home = refs(lab)
        d = Rule(f"Dim{receipt['dimensions']}", "dimension", kind, f, g)
        vals = [v.Value(i) for i in range(v.Lower(), v.Upper() + 1)]
        if o.IsDimWithRange():
            d.limits = [o.GetLowerBound(), o.GetUpperBound()]
        else:
            d.nominal = vals[0]
            if o.IsDimWithPlusMinusTolerance():
                d.allowed = [-o.GetLowerTolValue(), o.GetUpperTolValue()]
        if o.IsDimWithClassOfTolerance():
            _, hole, var, grade = (True, *o.GetClassOfTolerance())[-4:]
            word = VAR_[var] if hole else VAR_[var].lower()
            d.fit = word + GRADE_[grade][2:]
        if o.HasQualifier():
            d.qualifier = QUAL_[o.GetQualifier()]
        elif o.HasAngularQualifier():
            d.qualifier = "Angle" + ANG_[o.GetAngularQualifier()]
        d.marks = [DIM_MOD_[m] for m in _seq(o.GetModifiers())]
        dec = list(o.GetNbOfDecimalPlaces())
        d.decimals = [float(x) for x in dec] if any(dec) else None
        d.note = "; ".join(_text(o.GetDescription(i)) for i in range(o.NbDescriptions())) or None
        keep(home, d)
    tool.GetGeomToleranceLabels(labs)
    for lab in _seq(labs):
        o = _attr(lab, X.XCAFDoc_GeomTolerance).GetObject()
        kind = GEO_[o.GetType()]
        if kind == "None":
            receipt["pictures"] += 1
            continue
        receipt["geometric"] += 1
        f, _, home = refs(lab)
        g = Rule(f"Geo{receipt['geometric']}", "geometric", kind, f, zone=o.GetValue())
        shape, change, mat = ZONE_[o.GetTypeOfValue()], ZMOD_[o.GetZoneModifier()], MAT_[o.GetMaterialRequirementModifier()]
        g.zoneShape = None if shape == "None" else shape
        if change != "None":
            g.zoneChange, g.zoneChangeBy = change, o.GetValueOfZoneModifier()
        g.material = None if mat == "None" else mat
        g.greatestZone = o.GetMaxValueModifier() or None
        g.marks = [GEO_MOD_[m] for m in _seq(o.GetModifiers())]
        ds = Labels()
        X.XCAFDoc_DimTolTool.GetDatumWithObjectOfTolerLabels_s(lab, ds)
        order = {}
        for x in _seq(ds):
            pos = _attr(x, X.XCAFDoc_Datum).GetObject().GetPosition()
            text = next(t for y, t in marks[hash(x)] if y.IsEqual(x))
            head, *mods = text.split(" ")
            if pos in order:                          # two datums acting as one: A-B
                order[pos] = [order[pos][0] + "-" + head, *order[pos][1:]]
            else:
                order[pos] = [head, *mods]
        g.datums = [" ".join(order[k]) for k in sorted(order)]
        keep(home, g)
    text = File(path)
    _mend(text, parts, names, receipt)
    # a rule for the whole part: the kernel hands it over face by face, or drops it. The text still has it
    order, size = text.order(), [len(nm.faces) for nm in names]
    given = Counter()
    for k, (_, _, rules) in enumerate(parts):
        for r in rules:
            if r.rule == "geometric" and len({f for f in r.faces if "_f" in f}) == size[k]:
                r.faces, r.marks = [WHOLE], [m for m in r.marks if m != "AllOver"]
                given[(k, r.kind)] += 1
    for row in text.geometric():
        if row["whole"]:
            receipt["whole_part"] += 1
            k = next((order[i][0] for i in row["items"] if i in order), 0)
            kind = _kind(row["what"])
            if given[(k, kind)]:
                given[(k, kind)] -= 1
            else:
                parts[k][2].append(Rule(f"General{receipt['whole_part']}", "geometric", kind, [WHOLE], zone=row["zone"], datums=list(row["datums"])))
    return parts, receipt


def _mend(text, parts, names, receipt):
    """The kernel sometimes hands over a rule with some of its faces missing, or none. The text says which faces were
    meant. Its word is taken only when the faces it points at look the way the text describes them."""
    order = text.order()

    def named(items):
        """The text's faces by our names, and which part they are on. None when anything does not add up."""
        at = [order[i] for i in dict.fromkeys(items) if i in order]
        if not at or len({k for k, _ in at}) > 1 or at[0][0] >= len(names):
            return None, None
        k = at[0][0]
        nm = names[k]
        for item in {i for i in items if i in order}:
            i = order[item][1]
            told = text.looks([item])[0]
            if i >= len(nm.faces) or told not in (("nurbs",), _look(nm.faces[i])):     # a NURBS in the text may be a drilled hole to us
                return None, None
        return [f"{nm.prefix}_f{i}" for _, i in at], k

    def pair(rows, rules, same, attrs, new):
        left = list(rules)
        todo = []
        for row in rows:
            sides = row["items"] if len(attrs) == 2 else [row["items"]]
            want = [named(s) for s in sides]
            if row.get("whole") or any(w is None for w, _ in want):
                continue
            todo.append((row, [w for w, _ in want], want[0][1]))
        share = lambda r, want: sum(len(set(getattr(r, a)) & set(w)) for a, w in zip(attrs, want))
        whole = lambda r, want: all({x for x in getattr(r, a) if " " not in x} == set(w) for a, w in zip(attrs, want))
        for test in (whole, share, lambda r, want: not r.faces and not r.otherFaces):
            for t in list(todo):
                row, want, home = t
                fit = [r for r in left if same(row, r) and test(r, want)]
                if not fit:
                    continue
                r = max(fit, key=lambda r: share(r, want))
                left.remove(r)
                todo.remove(t)
                if row.get("allowed") and isinstance(row["allowed"][0], str) and not r.fit and re.fullmatch(r"[A-Za-z]+\d+", row["allowed"][0]):
                    r.fit = row["allowed"][0]
                if r.limits and not close(r.limits[0], row["values"][0]):
                    r.limits = list(row["values"])              # the kernel had taken the middle for the smallest
                    receipt["limits_put_right"] = receipt.get("limits_put_right", 0) + 1
                if test is not whole:
                    for a, w in zip(attrs, want):               # edges and corners stay as the kernel gave them
                        setattr(r, a, w + [x for x in getattr(r, a) if " " in x])
                    receipt["mended_from_the_text"] += 1
        for row, want, home in todo:                     # the kernel dropped the whole rule
            r = new(row, len(rules) + 1)
            if r is not None:
                for a, w in zip(attrs, want):
                    setattr(r, a, w)
                parts[home][2].append(r)
                rules.append(r)
                receipt["mended_from_the_text"] += 1
                receipt[r.rule if r.rule == "geometric" else "dimensions"] += 1

    def new_dimension(t, n):
        word = "".join(w.capitalize() for w in t["what"].split())
        kind = next((k for k in ("Location" + word, "Size" + word) if k in DIM), None)
        if kind is None or t["allowed"] and isinstance(t["allowed"][0], str):
            return None
        r = Rule(f"DimT{n}", "dimension", kind)
        if len(t["values"]) == 2:
            r.limits = t["values"]
        else:
            r.nominal, r.allowed = t["values"][0], list(t["allowed"]) if t["allowed"] else None
        return r

    def new_geometric(t, n):
        return Rule(f"GeoT{n}", "geometric", _kind(t["what"]), zone=t["zone"], zoneShape="Diameter" if t["round"] else None,
                    material=t["material"], datums=list(t["datums"]))
    receipt["mended_from_the_text"] = 0
    rules = [r for _, _, rs in parts for r in rs]
    close = lambda a, b: a is not None and b is not None and abs(a - b) < 1e-4
    same_size = lambda t, r: ((close(t["values"][0], r.nominal) if r.nominal is not None else close(t["values"][-1], (r.limits or [None])[-1]) and len(t["values"]) == 2)
                              and (r.allowed is None) == (not t["allowed"] or isinstance(t["allowed"][0], str))
                              and (r.allowed is None or close(t["allowed"][0], r.allowed[0]) and close(t["allowed"][1], r.allowed[1])))
    for sides, attrs in ((1, ("faces",)), (2, ("faces", "otherFaces"))):
        far = [r for r in rules if r.rule == "dimension" and r.kind.startswith("Location") == (sides == 2)]
        for r in far:
            if sides == 2 and not r.otherFaces and len(r.faces) == 2:       # both ends handed over in one list
                r.faces, r.otherFaces = r.faces[:1], r.faces[1:]
        pair([{**t, "items": t["items"] if sides == 2 else t["items"][0]} for t in text.dimensions() if len(t["items"]) == sides], far, same_size, attrs, new_dimension)
    pair(text.geometric(), [r for r in rules if r.rule == "geometric"],
         lambda t, r: r.kind == _kind(t["what"]) and close(t["zone"], r.zone) and tuple(d.split()[0] for d in r.datums) == t["datums"], ("faces",), new_geometric)
    have = {(k, r.letter): r for k, (_, _, rs) in enumerate(parts) for r in rs if r.kind == "DatumFeature"}
    for row in text.datums():
        faces, k = named(row["items"])
        if faces is None:
            continue
        if (k, row["letter"]) not in have:
            receipt["datums"] += 1
            parts[k][2].append(Rule(f"Datum{_camel(row['letter'])}", "datum", "DatumFeature", faces, letter=row["letter"]))
        elif set(have[k, row["letter"]].faces) < set(faces):
            have[k, row["letter"]].faces = faces
        else:
            continue
        receipt["mended_from_the_text"] += 1


def _kind(word):
    word = WORDS.get(word, word.replace("_", ""))
    return next(k for k in GEO if k.lower() == word)


def _look(face):
    """A face as p21.py describes it."""
    kind, n = exact.face_facts(exact.as_face(face))
    word = {"cylinder": "cylindrical", "cone": "conical", "sphere": "spherical", "torus": "toroidal"}.get(kind, kind)
    return (word, *(round(v, 4) for v in n[10:{"cone": 11}.get(kind, 12)]))


WORDS = {"surface_profile": "profileofsurface", "line_profile": "profileofline", "roundness": "circularityorroundness"}


def _put(seq_type, items, into):
    s = seq_type()
    for i in items:
        s.Append(i)
    into(s)


def write_step(parts, path, colours=None):
    """STEP AP242 with the rules attached to their faces. `parts` is [(name, solid, rules)], or with a fourth item: a
    function from a face's name to the face, when the solid was read from a file that has its own numbering. `colours` gives a part's name its red, green and blue."""
    doc = _document()
    tool, st = X.XCAFDoc_DocumentTool.DimTolTool_s(doc.Main()), X.XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    from nanocct.NCollection import (
        NCollection_Sequence__XCAFDimTolObjects_DatumSingleModif as DatMods,
    )
    from nanocct.NCollection import (
        NCollection_Sequence__XCAFDimTolObjects_DimensionModif as DimMods,
    )
    from nanocct.NCollection import (
        NCollection_Sequence__XCAFDimTolObjects_GeomToleranceModif as GeoMods,
    )
    skipped, taken = [], set()
    for n, (name, solid, rules, *how) in enumerate(parts):
        # the kernel takes two datums with one letter for one datum, even on two parts, and would hang every rule in the
        # file on the first part's face. So a letter used before gets a number here, and loses it again in the text
        mine = {r.letter for r in rules if r.letter}
        rename = {x: f"{x}~{n}" for x in mine & taken}
        taken |= mine
        if rename:
            swap = lambda text, new=rename: re.sub(r"^[^ ]+", lambda m: "-".join(new.get(x, x) for x in m[0].split("-")), text)
            rules = [replace(r, letter=rename.get(r.letter, r.letter), datums=[swap(d) for d in r.datums]) for r in rules]
        if not solid.Location().IsIdentity():         # the document keeps a part and its place apart, and loses the faces
            still = ShapeUpgrade_RemoveLocations()
            still.Remove(solid)
            solid = still.GetResult()
        lab = st.AddShape(solid, False)
        TDataStd_Name.Set_s(lab, TCollection_ExtendedString(name))
        if colours:
            red_green_blue = Quantity_Color(*colours[name], Quantity_TypeOfColor.Quantity_TOC_RGB)
            X.XCAFDoc_DocumentTool.ColorTool_s(doc.Main()).SetColor(lab, red_green_blue, X.XCAFDoc_ColorType.XCAFDoc_ColorSurf)
        prefix = next((f.rsplit("_f", 1)[0] for r in rules for f in r.faces + r.otherFaces if "_f" in f), name)
        find = how[0] if how else Names(solid, prefix).find if rules else None

        def labels(faces):
            out = Labels()
            for f in faces:
                sub = find(f)
                if sub is None:
                    raise ValueError(f"{name}: a rule names {f}, which this part does not have")
                got = st.AddSubShape(lab, sub)
                if got.IsNull():
                    ok, got = _found(st, lab, sub)
                out.Append(got)
            return out
        every = [f"{prefix}_f{i}" for i in range(len(exact.explore(solid, TopAbs_FACE)))]
        letters = {r.letter: r for r in rules if r.rule == "datum" and r.kind == "DatumFeature"}
        used = set()
        for r in rules:
            if r.rule == "dimension":
                o = D.XCAFDimTolObjects_DimensionObject()
                o.SetType(DIM[r.kind])
                if r.limits:
                    o.SetLowerBound(r.limits[0])
                    o.SetUpperBound(r.limits[1])
                else:
                    v = Reals(1, 3 if r.allowed else 1)
                    for i, x in enumerate([r.nominal, *([-r.allowed[0], r.allowed[1]] if r.allowed else [])], 1):
                        v.SetValue(i, x)
                    o.SetValues(v)
                if r.fit:
                    word, grade = re.match(r"([A-Za-z]+)(\d+)", r.fit).groups()
                    o.SetClassOfTolerance(word[0].isupper(), VAR[word.upper()], GRADE["IT" + grade])
                if r.qualifier and r.qualifier.startswith("Angle"):
                    o.SetAngularQualifier(ANG[r.qualifier[5:]])
                elif r.qualifier:
                    o.SetQualifier(QUAL[r.qualifier])
                if r.marks:
                    _put(DimMods, [DIM_MOD[m] for m in r.marks], o.SetModifiers)
                if r.decimals:
                    o.SetNbOfDecimalPlaces(*map(int, r.decimals))
                if r.note:
                    o.AddDescription(TCollection_HAsciiString(r.note), TCollection_HAsciiString("note"))
                d = tool.AddDimension()
                tool.SetDimension(labels(r.faces), labels(r.otherFaces), d)
                X.XCAFDoc_Dimension.Set_s(d).SetObject(o)
            elif r.rule == "geometric":
                o = D.XCAFDimTolObjects_GeomToleranceObject()
                o.SetType(GEO[r.kind])
                o.SetValue(r.zone)
                if r.zoneShape:
                    o.SetTypeOfValue(ZONE[r.zoneShape])
                if r.zoneChange:
                    o.SetZoneModifier(ZMOD[r.zoneChange])
                    o.SetValueOfZoneModifier(r.zoneChangeBy or 0.0)
                if r.material:
                    o.SetMaterialRequirementModifier(MAT[r.material])
                if r.greatestZone:
                    o.SetMaxValueModifier(r.greatestZone)
                marks = list(r.marks)
                faces = r.faces
                if faces == [WHOLE]:                  # the kernel cannot write "the whole part", so it is said face by face
                    faces = every
                    marks += [] if "AllOver" in marks else ["AllOver"]
                if marks:
                    _put(GeoMods, [GEO_MOD[m] for m in marks], o.SetModifiers)
                t = tool.AddGeomTolerance()
                tool.SetGeomTolerance(labels(faces), t)
                X.XCAFDoc_GeomTolerance.Set_s(t).SetObject(o)
                for pos, text in enumerate(r.datums, 1):
                    head, *mods = text.split(" ")
                    for letter in head.split("-"):
                        used.add(letter)
                        _datum(tool, labels, letters.get(letter), letter, mods, DatMods, pos, t)
        for r in rules:
            if r.rule == "datum" and (r.target or r.letter not in used):
                if r.target:
                    skipped.append(r.id)
                    continue
                _datum(tool, labels, r, r.letter, [], DatMods, 0, None)
    w = STEPCAFControl_Writer()
    w.SetDimTolMode(True)
    w.SetNameMode(True)
    w.SetColorMode(bool(colours))
    Interface_Static.SetCVal_s("write.step.schema", "AP242DIS")
    Interface_Static.SetCVal_s("write.step.unit", "MM")
    if not w.Transfer(doc) or w.Write(str(path)) != IFSelect_RetDone:
        raise ValueError(f"cannot write {path}")
    text = Path(path).read_text(encoding="utf-8")
    Path(path).write_text(re.sub(r"'([^'~]+)~\d+'", r"'\1'", text), encoding="utf-8")
    _true_fits(path, [r.fit for p in parts for r in p[2] if r.fit])
    return {"datum_targets_left_out": skipped}


def _true_fits(path, fits):
    """OpenCASCADE 8.0.2 writes an H7 hole as H9: two grades looser, with no warning. Put the grade back in the text."""
    if not fits:
        return
    with open(path, encoding="latin-1") as f:
        text = f.read()
    todo = iter(fits)

    def right(m):
        want = re.match(r"([A-Za-z]+)(\d+)", next(todo))
        if want.group(1) != m.group(1):
            raise ValueError(f"{path}: fits came out in another order than they went in")
        return f"LIMITS_AND_FITS('{want.group(1)}','{m.group(2)}','{want.group(2)}'"
    text, n = re.subn(r"LIMITS_AND_FITS\s*\(\s*'(\w+)'\s*,\s*'(\w*)'\s*,\s*'(\w*)'", right, text)
    if n != len(fits):
        raise ValueError(f"{path}: {len(fits)} fits went in and {n} came out")
    with open(path, "w", encoding="latin-1") as f:
        f.write(text)


def _found(st, lab, sub):
    from nanocct.TDF import TDF_Label
    got = TDF_Label()
    return st.FindSubShape(lab, sub, got), got


def _datum(tool, labels, rule, letter, mods, seq_type, pos, tol):
    o = D.XCAFDimTolObjects_DatumObject()
    o.SetName(TCollection_HAsciiString(letter))
    if pos:
        o.SetPosition(pos)
    plain = [m for m in mods if "=" not in m]
    if plain:
        _put(seq_type, [DAT_MOD[m] for m in plain], o.SetModifiers)
    for m in mods:
        if "=" in m:
            k, v = m.split("=")
            o.SetModifierWithValue(DAT_VAL[k], float(v))
    d = tool.AddDatum()
    if rule is not None and rule.faces:
        tool.SetDatum(labels(rule.faces), d)
    X.XCAFDoc_Datum.Set_s(d).SetObject(o)
    if tol is not None:
        tool.SetDatumToGeomTol(d, tol)


# ---------------------------------------------------------------- files
def step_to_x3d(step, x3d, title=None):
    parts, receipt = read_step(step)
    nodes = [write_rules(exact.part_node(s, n), rules) for n, s, rules in parts]
    exact.save(exact.scene(nodes, title or f"{parts[0][0]} with its tolerances"), x3d)
    return receipt


def finder(node, part):
    """From a name in the file to the face, edge or corner of the solid that was read from it."""
    names = {f.get("DEF"): s for f, s in zip(node.iter("CADFace"), part.faces)}
    names |= {f"edge {k}": e for k, e in part.edges.items()} | {f"corner {k}": v for k, v in part.corners.items()}
    return names.get


def x3d_to_step(x3d, step):
    parts = []
    for node in ET.parse(x3d).getroot().iter("CADPart"):
        if not node.get("USE"):
            p = exact.read_part(node)
            parts.append((node.get("name"), p.shape, read_rules(node), finder(node, p)))
    return write_step(parts, step)


if __name__ == "__main__":
    a, b = sys.argv[1:3]
    print(json.dumps(x3d_to_step(a, b) if a.endswith(".x3d") else step_to_x3d(a, b), indent=1))
