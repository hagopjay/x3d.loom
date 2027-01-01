"""What a STEP file says about tolerances, read from its text alone. No CAD kernel, so it can referee one.

    python -m supercad.p21 part.step

Used on both ends of a round trip: once on the file that went in, once on the file that came out. The reader in
`tolerance.py` never sees these numbers.
"""
from __future__ import annotations

import re
import sys
from collections import Counter

TOKEN = re.compile(r"'(?:[^']|'')*'|#\d+|[-+]?\d+\.?\d*(?:[Ee][-+]?\d+)?|\.[A-Z0-9_]+\.|[A-Z][A-Z0-9_]*|[(),$*]")
SIZE = ("DIMENSIONAL_SIZE", "DIMENSIONAL_SIZE_WITH_PATH", "ANGULAR_SIZE")
PLACE = ("DIMENSIONAL_LOCATION", "DIMENSIONAL_LOCATION_WITH_PATH", "DIRECTED_DIMENSIONAL_LOCATION", "ANGULAR_LOCATION")
SURFACES = {"PLANE": 0, "CYLINDRICAL_SURFACE": 1, "CONICAL_SURFACE": 1, "SPHERICAL_SURFACE": 1, "TOROIDAL_SURFACE": 2}


def parse(path):
    """{number: {keyword: arguments}}. A complex instance holds several keywords."""
    text = re.sub(r"/\*.*?\*/", "", open(path, encoding="latin-1").read(), flags=re.S)
    out = {}
    for m in re.finditer(r"#(\d+)\s*=\s*((?:'(?:[^']|'')*'|[^;'])*);", text[text.index("DATA;"):]):
        tok = TOKEN.findall(m.group(2))
        at = 0

        def group():
            nonlocal at
            got = []
            at += 1
            while tok[at] != ")":
                t = tok[at]
                if t == "(":
                    got.append(group())
                elif t == ",":
                    at += 1
                elif t[0].isalpha():
                    at += 1
                    got.append((t, group()))
                else:
                    got.append(int(t[1:]) if t[0] == "#" else _plain(t))
                    at += 1
            at += 1
            return got
        if tok[0] == "(":
            out[int(m.group(1))] = dict(group())
        else:
            at = 1
            out[int(m.group(1))] = {tok[0]: group()}
    return out




def _plain(t):
    if t[0] == "'":
        return t[1:-1]
    if t in "$*" or t[0] == ".":
        return t
    return float(t)


class File:
    def __init__(self, path):
        self.e = parse(path)
        self.items = {}                                 # shape aspect -> what it marks on the solid
        self.kids = {}
        for n, x in self.e.items():
            for k in ("GEOMETRIC_ITEM_SPECIFIC_USAGE", "ITEM_IDENTIFIED_REPRESENTATION_USAGE"):
                if k in x:
                    what = x[k][4]
                    self.items.setdefault(x[k][2], []).extend(self._flat(what))
            if "SHAPE_ASPECT_RELATIONSHIP" in x:
                a = x["SHAPE_ASPECT_RELATIONSHIP"]
                self.kids.setdefault(a[2], []).append(a[3])
        self.mm = {n: self._factor(n) for n, x in self.e.items() if "LENGTH_UNIT" in x or "PLANE_ANGLE_UNIT" in x}

    @staticmethod
    def _flat(v):
        if isinstance(v, tuple):
            v = v[1]
        return [w for u in v for w in File._flat(u)] if isinstance(v, list) else [v] if isinstance(v, int) else []

    def _factor(self, n):
        x = self.e[n]
        if "CONVERSION_BASED_UNIT" in x:
            m = self.e[x["CONVERSION_BASED_UNIT"][1]]
            v, unit = next(iter(m.values()))[:2] if "LENGTH_MEASURE_WITH_UNIT" in m or "PLANE_ANGLE_MEASURE_WITH_UNIT" in m else (m["MEASURE_WITH_UNIT"])[:2]
            return v[1][0] * self._factor(unit)
        si = x.get("SI_UNIT", ["$"])[0]
        return {".MILLI.": 1.0, ".CENTI.": 10.0, "$": 1000.0, ".MICRO.": 1e-3}[si] if "LENGTH_UNIT" in x else 57.29577951308232

    def number(self, n):
        """A measure in millimetres or degrees, whatever the file counts in."""
        for k, a in self.e[n].items():
            if k.endswith("MEASURE_WITH_UNIT") and a:
                return a[0][1][0] * self.mm.get(a[1], 1.0)
        return None

    def faces(self, aspect, seen=()):
        """The faces a shape aspect stands for, itself or through the group it names."""
        got = [i for i in self.items.get(aspect, [])]
        for k in self.kids.get(aspect, []):
            if k not in seen and "DATUM" not in self.e[k]:
                got += self.faces(k, (*seen, aspect))
        return got

    def looks(self, items):
        """How a face or edge would be told apart by its own geometry: its kind and its radii."""
        out = []
        for i in set(items):
            x = self.e[i]
            if i not in self.body:                          # a centre line, a sketch or a helper sheet: not on the solid
                continue
            if "ADVANCED_FACE" in x:
                kind, a = next(iter(self.e[x["ADVANCED_FACE"][2]].items()))
                if kind in SURFACES:
                    r = tuple(round(v * self.length, 4) for v in a[2:2 + SURFACES[kind]])
                    out.append((kind.split("_")[0].lower(), *r))
                else:
                    out.append(("nurbs",))
            else:
                out.append((next(iter(x)).lower(),))
        return out

    @property
    def length(self):
        """Millimetres in the unit the geometry is drawn in."""
        if not hasattr(self, "_length"):
            solids = {n for n, x in self.e.items() if "MANIFOLD_SOLID_BREP" in x or "BREP_WITH_VOIDS" in x}
            ctx = next(a[2] for x in self.e.values() for a in x.values() if len(a) == 3 and isinstance(a[1], list) and isinstance(a[2], int)
                       and solids & {i for i in a[1] if isinstance(i, int)} and "GLOBAL_UNIT_ASSIGNED_CONTEXT" in self.e[a[2]])
            self._length = next(self.mm[u] for u in self.e[ctx]["GLOBAL_UNIT_ASSIGNED_CONTEXT"][0] if "LENGTH_UNIT" in self.e[u])
        return self._length

    def dimensions(self):
        """One row per dimension: what it is, its size, how far it may stray, and what the marked faces look like."""
        plus = {}
        for x in self.e.values():
            if "PLUS_MINUS_TOLERANCE" in x:
                how, dim = x["PLUS_MINUS_TOLERANCE"]
                h = self.e[how]
                if "TOLERANCE_VALUE" in h:
                    plus[dim] = tuple(self.number(i) for i in h["TOLERANCE_VALUE"])
                elif "LIMITS_AND_FITS" in h:
                    plus[dim] = ("".join(h["LIMITS_AND_FITS"][i] for i in (0, 2)),)
        rows = []
        for x in self.e.values():
            if "DIMENSIONAL_CHARACTERISTIC_REPRESENTATION" not in x:
                continue
            dim, rep = x["DIMENSIONAL_CHARACTERISTIC_REPRESENTATION"]
            d = self.e[dim]
            vals = {}
            for i in next(iter(self.e[rep].values()))[1]:
                v = self.number(i)
                if v is not None:
                    name = (self.e[i].get("REPRESENTATION_ITEM") or [""])[0]
                    vals.setdefault("limit" if "limit" in name else "value", []).append(v)
            if "DIMENSIONAL_SIZE_WITH_DATUM_FEATURE" in d:   # a dimension that is a datum as well
                a = d["DIMENSIONAL_SIZE_WITH_DATUM_FEATURE"]
                what, sides = a[5], [self.faces(a[4])]
            elif any(k in d for k in SIZE):
                k = next(k for k in SIZE if k in d)
                what, sides = d[k][1], [self.faces(d[k][0])]
            else:
                rel = d.get("SHAPE_ASPECT_RELATIONSHIP") or next(d[k] for k in PLACE if k in d)
                what, sides = rel[0], [self.faces(rel[2]), self.faces(rel[3])]
            if "ANGULAR_LOCATION" in d or "ANGULAR_SIZE" in d:
                what = "angle"
            rows.append({"what": what or "distance", "values": sorted(vals.get("limit") or vals.get("value", [])), "allowed": plus.get(dim),
                         "on": [sorted(self.looks(s)) for s in sides], "items": sides})
        return rows

    def geometric(self):
        """One row per geometric tolerance: flatness, position and their family."""
        rows = []
        for n, x in self.e.items():
            kinds = [k for k in x if k.endswith("_TOLERANCE") and k not in ("GEOMETRIC_TOLERANCE", "PLUS_MINUS_TOLERANCE", "MODIFIED_GEOMETRIC_TOLERANCE")]
            if not kinds:
                continue
            a = x.get("GEOMETRIC_TOLERANCE") or x[kinds[0]]
            refs = x.get("GEOMETRIC_TOLERANCE_WITH_DATUM_REFERENCE") or (x[kinds[0]][4:5] if len(x[kinds[0]]) > 4 else [])
            letters = [self._letters(r) for r in self._flat(refs)]
            where = a[3]
            on = self.faces(where)
            if not on and any(k in self.e[where] for k in SIZE):
                k = next(k for k in SIZE if k in self.e[where])
                on = self.faces(self.e[where][k][0])
            marks = [m.strip(".") for m in self._words(x.get("GEOMETRIC_TOLERANCE_WITH_MODIFIERS", []))]
            home = {self.order()[i][0] for i in on if i in self.order()}
            whole = "PRODUCT_DEFINITION_SHAPE" in self.e[where] or len(home) == 1 and len(set(on)) == sum(k in home for k, _ in self.order().values())
            rows.append({"round": n in self.round, "material": "L" if "LEAST_MATERIAL_REQUIREMENT" in marks else "M" if "MAXIMUM_MATERIAL_REQUIREMENT" in marks else None,
                         "whole": whole, "what": kinds[0][:-10].lower(), "zone": self.number(a[2]) if isinstance(a[2], int) else None,
                         "datums": tuple(sum(letters, ())), "on": [] if whole else sorted(self.looks(on)), "items": on or self._skin_of(where)})
        return rows

    def _skin_of(self, shape):
        """The faces of the solid that a product's shape is drawn with, for a tolerance that names no face."""
        drawn = {i for x in self.e.values() if "SHAPE_DEFINITION_REPRESENTATION" in x and x["SHAPE_DEFINITION_REPRESENTATION"][0] == shape
                 for i in self._flat([x["SHAPE_DEFINITION_REPRESENTATION"][1]])}
        while True:                                          # a representation may point at another that holds the solid
            more = {j for x in self.e.values() if "SHAPE_REPRESENTATION_RELATIONSHIP" in x or "REPRESENTATION_RELATIONSHIP" in x
                    for a in [x.get("REPRESENTATION_RELATIONSHIP") or x["SHAPE_REPRESENTATION_RELATIONSHIP"]] if set(a[2:4]) & drawn for j in a[2:4] if isinstance(j, int)}
            if more <= drawn:
                break
            drawn |= more
        solids = {i for d in drawn for a in self.e[d].values() if len(a) > 1 and isinstance(a[1], list) for i in a[1] if isinstance(i, int)}
        at = [n for n, x in self.e.items() if "MANIFOLD_SOLID_BREP" in x or "BREP_WITH_VOIDS" in x]
        home = {at.index(i) for i in solids if i in at}
        return [f for f, (k, _) in self.order().items() if k in home] if len(home) == 1 else []

    @property
    def round(self):
        """The tolerances whose zone is a tube or a disc."""
        if not hasattr(self, "_round"):
            self._round = set()
            for x in self.e.values():
                if "TOLERANCE_ZONE" in x:
                    z = x["TOLERANCE_ZONE"]
                    if "circular" in str(self.e[z[5]]).lower() and "between" not in str(self.e[z[5]]).lower():
                        self._round |= set(self._flat(z[4]))
        return self._round

    @staticmethod
    def _words(v):
        return [w for u in v for w in File._words(u)] if isinstance(v, list) else [v] if isinstance(v, str) else []

    def order(self):
        """Where each face stands: which solid, and its place in that solid's shell. Readers keep this order."""
        if hasattr(self, "_order"):
            return self._order
        out, k = {}, 0
        for x in self.e.values():
            shell = (x.get("MANIFOLD_SOLID_BREP") or x.get("BREP_WITH_VOIDS") or [None, None])[1]
            if shell is not None:
                for i, f in enumerate(next(iter(self.e[shell].values()))[1]):
                    out[f] = (k, i)
                k += 1
        self._order = out
        return out

    @property
    def body(self):
        """Everything that is part of a solid's skin: its faces, their edges, their corners."""
        if not hasattr(self, "_body"):
            down = {"FACE_OUTER_BOUND": 1, "FACE_BOUND": 1, "EDGE_LOOP": 1, "ORIENTED_EDGE": 3, "EDGE_CURVE": slice(1, 3), "VERTEX_LOOP": 1}
            self._body, todo = set(), list(self.order())
            while todo:
                n = todo.pop()
                if n in self._body:
                    continue
                self._body.add(n)
                x = self.e[n]
                if "ADVANCED_FACE" in x:
                    todo += self._flat(x["ADVANCED_FACE"][1])
                else:
                    todo += [i for k, a in down.items() if k in x for i in self._flat(x[k][a])]
        return self._body

    def datums(self):
        """One row per letter: the faces a measurement starts from."""
        rows = []
        for n, x in self.e.items():
            if "DATUM" in x:
                on = [i for y in self.e.values() if "SHAPE_ASPECT_RELATIONSHIP" in y and y["SHAPE_ASPECT_RELATIONSHIP"][3] == n
                      and "PLACED_DATUM_TARGET_FEATURE" not in self.e[y["SHAPE_ASPECT_RELATIONSHIP"][2]] for i in self.faces(y["SHAPE_ASPECT_RELATIONSHIP"][2])]
                rows.append({"what": "datum", "letter": x["DATUM"][4], "on": sorted(self.looks(on))} | {"items": on})
        return rows

    def _letters(self, n):
        x = self.e[n]
        if "DATUM" in x:
            return (x["DATUM"][4],)
        if "DATUM_SYSTEM" in x:
            return sum((self._letters(i) for i in self._flat(x["DATUM_SYSTEM"][4])), ())
        for k in ("DATUM_REFERENCE_COMPARTMENT", "DATUM_REFERENCE_ELEMENT"):
            if k in x:
                base = x[k][4]
                got = [self._letters(i) for i in self._flat(base)]
                return ("-".join(sorted(g[0] for g in got)),)
        if "SHAPE_ASPECT" in x and "GENERAL_DATUM_REFERENCE" in x:
            base = x["GENERAL_DATUM_REFERENCE"][0]
            return ("-".join(sorted(self._letters(i)[0] for i in self._flat(base))),)
        if "DATUM_REFERENCE" in x:
            return self._letters(x["DATUM_REFERENCE"][1])
        return ()


def tally(rows, digits=3):
    """Rows as a countable bag, so that two files compare whatever order they were written in. The nudge keeps halves together:
    11.1125 written as 11.112499999 must not land on the other side."""
    f = lambda v: round(v + 1e-6, digits) + 0.0 if isinstance(v, float) else tuple(f(i) for i in v) if isinstance(v, (list, tuple)) else v
    return Counter(tuple((k, f(v)) for k, v in sorted(r.items()) if k != "items") for r in rows)


if __name__ == "__main__":
    F = File(sys.argv[1])
    for r in F.dimensions() + F.geometric():
        print(r)
