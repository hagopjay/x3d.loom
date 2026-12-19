#!/usr/bin/env python3
"""Drillfield Tower: a synthetic IFC4 multi-family high-rise that changes over time, with a ledger of every change.

No real model of a building under design and construction is public with its revision history, so this one
is made. A design state (storeys, core, column sizes, facade, window types, balconies, unit layout,
construction status, surveyed deviations) is turned into a complete IFC4 file. Each revision applies named
change orders to that state and rebuilds the whole file, so every element keeps its GlobalId across
revisions: GlobalIds come from uuid5 of a stable key such as "column/L03/C2-B".

  python3 synth_tower.py OUT_DIR        writes r00.ifc ... r06.ifc, ledger.json, site.json

The ledger lists each revision's change orders and, for every element they touch, the kind of change
expected (added, removed, moved, reshaped, retyped, material, property). It is derived from the design
state, so it is only a claim about what the builder meant to change. ifc_rev_diff.py reads nothing but
the IFC files and checks that claim both ways (an unlogged change and a phantom entry both fail).

The building is hypothetical. It stands on the Virginia Tech Drillfield because x3d.demo's geo-bim
pipeline already has ground, imagery and a datum there. Nothing about it is a real project.
Needs ifcopenshell (0.9.0.post1) and pyproj.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
import uuid
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid

NS = uuid.UUID("6f1d9a0e-3c3b-4f52-9b2e-7d1f0c4a8e21")  # fixed: GlobalIds must not change between runs
SITE = {"lat": 37.22895, "lon": -80.42290, "ortho": 625.0, "epsg": 32617, "zone": "17N",
        "note": "hypothetical tower placed on the VT Drillfield lawn, north-east of the geo-bim Confluence site"}

# Plan, metres. x east (5 column lines A..E), y north (3 lines 1..3). Core in the middle bay.
GRID_X = [0.0, 8.0, 16.0, 24.0, 32.0]
GRID_Y = [0.0, 10.0, 20.0]
GROUND_H, TYP_H, SLAB_T = 4.5, 3.15, 0.25
CORE = (13.0, 7.0, 19.0, 13.0)  # x0, y0, x1, y1 of the core's outer face
WALL_T, CORE_T = 0.25, 0.30
# the facade hangs outboard of the columns: its inner face sits FACADE_GAP off the grid, clear of the
# largest column (0.75 m), and the slab edge runs out under its outer face
FACADE_GAP = 0.40
EDGE = FACADE_GAP + WALL_T
WINDOW_TYPES = {"W-A": (1.5, 1.8), "W-B": (1.2, 1.8), "W-C": (2.4, 1.95)}  # head at most 2.85 m: the soffit is at 2.9
MATERIALS = {"Concrete C40/50": "stone", "Brick veneer": "brick", "Fibre cement panel": "fibre-cement",
             "Glass IGU": "glass", "Steel": "steel"}


def gid(key: str) -> str:
    return ifcopenshell.guid.compress(uuid.uuid5(NS, key).hex)


# ---------------------------------------------------------------- design state and change orders

def base_state() -> dict:
    return {
        "storeys": 10,
        "core": list(CORE),
        "column_size": {},                    # "L00/C2-B" (row 2, line B) -> side (m); default 0.6
        "window_type": {"S": "W-A", "N": "W-A", "E": "W-B", "W": "W-B"},
        "facade": {"S": "Brick veneer", "N": "Brick veneer", "E": "Brick veneer", "W": "Brick veneer"},
        "balconies": False,
        "merged_units": [],                   # [storey, "W"]: the two west units of that storey become one
        "removed_walls": [],
        "status": {},                         # element key -> [status, date]
        "deviation": {},                      # element key -> [dx, dy, dz] surveyed offset (m)
        "fire_rating_core": "2h",
    }


def co_add_storeys(s, n):
    s["storeys"] += n


def co_grow_core(s, dx):
    x0, y0, x1, y1 = s["core"]
    s["core"] = [x0 - dx, y0, x1 + dx, y1]


REVISIONS = [
    ("r00", "2027-01-15", "Schematic design", []),
    ("r01", "2027-03-01", "Design development", [
        ("ASI-003", "Owner adds four storeys (L10 to L13)", lambda s: co_add_storeys(s, 4)),
        ("ASI-004", "Core widened 0.5 m each side for a second elevator", lambda s: co_grow_core(s, 0.5)),
        ("ASI-005", "South windows become W-C (2.4 x 1.95 m) for the river view",
         lambda s: s["window_type"].update(S="W-C")),
        ("ASI-006", "Balconies on the south face from L02 up", lambda s: s.update(balconies=True)),
    ]),
    ("r02", "2027-05-10", "Structural RFI", [
        ("RFI-012", "Columns on line C at L00 to L02 grow from 600 to 750 mm",
         lambda s: s["column_size"].update({f"L{l:02d}/C{i}-C": 0.75 for l in range(3) for i in (1, 2, 3)})),
        ("RFI-014", "Core walls rated 3 h (code review)", lambda s: s.update(fire_rating_core="3h")),
    ]),
    ("r03", "2027-06-20", "Value engineering", [
        ("VE-02", "East and west facades change from brick to fibre cement",
         lambda s: s["facade"].update(E="Fibre cement panel", W="Fibre cement panel")),
    ]),
    ("r04", "2027-09-01", "Construction progress", [
        ("PR-0901", "Structure L00 to L05 installed, L06 to L07 under construction",
         lambda s: s["status"].update(progress_keys(s, installed=range(6), building=range(6, 8), date="2027-09-01"))),
    ]),
    ("r05", "2027-11-15", "As-built survey", [
        ("SV-011", "Slab L03 surveyed 18 mm low", lambda s: s["deviation"].update({"slab/L03": [0.0, 0.0, -0.018]})),
        ("SV-012", "Column L01/C2-B out of plumb, 12 mm east at its base",
         lambda s: s["deviation"].update({"column/L01/C2-B": [0.012, 0.0, 0.0]})),
        ("PR-1115", "Structure L06 to L09 installed, L10 to L11 under construction",
         lambda s: s["status"].update(progress_keys(s, installed=range(6, 10), building=range(10, 12), date="2027-11-15"))),
    ]),
    ("r06", "2028-01-10", "Change order", [
        ("CO-021", "Units 1201 and 1202 merge into one penthouse; the party wall goes",
         lambda s: (s["merged_units"].append([12, "W"]), s["removed_walls"].append("party/L12/W"))),
    ]),
]


def progress_keys(s, installed, building, date):
    out = {}
    for l in list(installed) + list(building):
        st = "Installed" if l in installed else "UnderConstruction"
        for k in structure_keys(s, l):
            out[k] = [st, date]
    return out


def structure_keys(s, l):
    ks = [f"slab/L{l:02d}"] + [f"column/L{l:02d}/{c}" for c in column_names()]
    ks += [f"core/L{l:02d}/{side}" for side in "SNEW"]
    return ks


def column_names():
    return [f"C{i + 1}-{'ABCDE'[j]}" for i in range(len(GRID_Y)) for j in range(len(GRID_X))]


# ---------------------------------------------------------------- the elements a state implies

def storey_z(l: int) -> float:
    return 0.0 if l == 0 else GROUND_H + (l - 1) * TYP_H


def storey_h(l: int) -> float:
    return GROUND_H if l == 0 else TYP_H


def elements(s: dict) -> list[dict]:
    """Every product as a plain record: key, class, storey, placement, box, type, material, psets."""
    out = []
    W, D = GRID_X[-1], GRID_Y[-1]
    for l in range(s["storeys"] + 1):  # the last index is the roof
        z, roof = storey_z(l), l == s["storeys"]
        sk = f"L{l:02d}" if not roof else "RF"
        dz = s["deviation"].get(f"slab/{sk}", [0, 0, 0])
        out.append(rec(f"slab/{sk}", "IfcSlab", l, [-EDGE + dz[0], -EDGE + dz[1], z - SLAB_T + dz[2]],
                       [W + 2 * EDGE, D + 2 * EDGE, SLAB_T], "Concrete C40/50",
                       {"Pset_SlabCommon": {"LoadBearing": True, "IsExternal": roof}},
                       predef="ROOF" if roof else "FLOOR", name=f"Slab {sk}"))
        if roof:
            break
        h = storey_h(l) - SLAB_T
        for c in column_names():
            i, j = int(c[1]) - 1, "ABCDE".index(c[-1])
            side = s["column_size"].get(f"{sk}/{c}", 0.6)
            dv = s["deviation"].get(f"column/{sk}/{c}", [0, 0, 0])
            out.append(rec(f"column/{sk}/{c}", "IfcColumn", l,
                           [GRID_X[j] - side / 2 + dv[0], GRID_Y[i] - side / 2 + dv[1], z + dv[2]],
                           [side, side, h], "Concrete C40/50", {"Pset_ColumnCommon": {"LoadBearing": True}},
                           name=f"Column {c} {sk}"))
        x0, y0, x1, y1 = s["core"]
        core = {"S": ([x0, y0, z], [x1 - x0, CORE_T, h]), "N": ([x0, y1 - CORE_T, z], [x1 - x0, CORE_T, h]),
                "W": ([x0, y0 + CORE_T, z], [CORE_T, y1 - y0 - 2 * CORE_T, h]),
                "E": ([x1 - CORE_T, y0 + CORE_T, z], [CORE_T, y1 - y0 - 2 * CORE_T, h])}
        for side, (o, b) in core.items():
            out.append(rec(f"core/{sk}/{side}", "IfcWall", l, o, b, "Concrete C40/50",
                           {"Pset_WallCommon": {"LoadBearing": True, "IsExternal": False,
                                                "FireRating": s["fire_rating_core"]}},
                           predef="SHEAR", name=f"Core wall {side} {sk}"))
        # S and N run the full width and take the corners; W and E stop at their inner faces
        ext = {"S": ([-EDGE, -EDGE, z], [W + 2 * EDGE, WALL_T, h]), "N": ([-EDGE, D + FACADE_GAP, z], [W + 2 * EDGE, WALL_T, h]),
               "W": ([-EDGE, -FACADE_GAP, z], [WALL_T, D + 2 * FACADE_GAP, h]),
               "E": ([W + FACADE_GAP, -FACADE_GAP, z], [WALL_T, D + 2 * FACADE_GAP, h])}
        for side, (o, b) in ext.items():
            out.append(rec(f"facade/{sk}/{side}", "IfcWall", l, o, b, s["facade"][side],
                           {"Pset_WallCommon": {"LoadBearing": False, "IsExternal": True, "FireRating": "1h"}},
                           name=f"Facade {side} {sk}"))
            wt = s["window_type"][side]
            ww, wh = WINDOW_TYPES[wt]
            # two windows per structural bay, at its quarter points, so no window meets a column line
            lines = GRID_X if side in "SN" else GRID_Y
            centres = [a + f * (b - a) for a, b in zip(lines, lines[1:]) for f in (0.25, 0.75)]
            for k, c in enumerate(centres):
                sill = z + (0.9 if l else 0.6)
                # no openings are cut: the frame stands 20 mm proud of both wall faces so nothing is coplanar
                if side in "SN":
                    wo, wb = [c - ww / 2, o[1] - 0.02, sill], [ww, WALL_T + 0.04, wh]
                else:
                    wo, wb = [o[0] - 0.02, c - ww / 2, sill], [WALL_T + 0.04, ww, wh]
                out.append(rec(f"window/{sk}/{side}{k + 1:02d}", "IfcWindow", l, wo, wb, "Glass IGU",
                               {"Pset_WindowCommon": {"IsExternal": True}}, type_=wt,
                               name=f"Window {side}{k + 1:02d} {sk}"))
        if s["balconies"] and l >= 2:
            for k in range(4):
                out.append(rec(f"balcony/{sk}/S{k + 1}", "IfcSlab", l, [k * 8 + 1.0, -EDGE - 1.55, z - 0.2], [6.0, 1.55, 0.2],
                               "Concrete C40/50", {"Pset_SlabCommon": {"LoadBearing": False, "IsExternal": True}},
                               predef="USERDEFINED", object_type="BALCONY", name=f"Balcony S{k + 1} {sk}"))
        # units: four per storey from L01 (west/east of the core, south/north of y = 10), lobby on L00
        if l == 0:
            out.append(rec("space/L00/lobby", "IfcSpace", l, [0, 0, z], [W, D, h], None,
                           {"DT_Unit": {"Use": "Lobby and retail"}}, name="Lobby L00"))
            continue
        merged = [l, "W"] in s["merged_units"]
        units = {"SW": [0, 0, x0, D / 2], "NW": [0, D / 2, x0, D], "SE": [x1, 0, W, D / 2], "NE": [x1, D / 2, W, D]}
        if merged:
            units.pop("NW")
            units["SW"] = [0, 0, x0, D]
        for u, (ux0, uy0, ux1, uy1) in units.items():
            num = f"{l:02d}{['SW', 'NW', 'SE', 'NE'].index(u) + 1:02d}"
            area = round((ux1 - ux0) * (uy1 - uy0), 2)
            out.append(rec(f"space/{sk}/{u}", "IfcSpace", l, [ux0, uy0, z], [ux1 - ux0, uy1 - uy0, h], None,
                           {"DT_Unit": {"Use": "Residential", "UnitNumber": num, "Bedrooms": 3 if merged and u == "SW" else 2,
                                        "GrossArea": area}}, name=f"Unit {num}"))
        if f"party/{sk}/W" not in s["removed_walls"]:
            out.append(rec(f"party/{sk}/W", "IfcWall", l, [-FACADE_GAP, D / 2 + 0.3, z], [x0 + FACADE_GAP, 0.2, h], "Concrete C40/50",
                           {"Pset_WallCommon": {"LoadBearing": False, "IsExternal": False, "FireRating": "1h"}},
                           predef="PARTITIONING", name=f"Party wall W {sk}"))
    for r in out:
        st = s["status"].get(r["key"])
        if st:
            r["psets"]["DT_Status"] = {"Status": st[0], "StatusDate": st[1]}
    return out


def rec(key, cls, storey, origin, box, material, psets, type_=None, predef=None, object_type=None, name=None):
    if material:
        psets = {**psets, "DT_Appearance": {"Surface": MATERIALS[material]}}
    return {"key": key, "class": cls, "storey": storey, "origin": [round(v, 6) for v in origin],
            "box": [round(v, 6) for v in box], "material": material, "psets": psets, "type": type_,
            "predef": predef, "object_type": object_type, "name": name or key, "guid": gid(key)}


# ---------------------------------------------------------------- IFC writer

def write_ifc(s: dict, rev: str, date: str, title: str, path: Path) -> dict:
    f = ifcopenshell.file(schema="IFC4")
    f.header.file_name.name = path.name
    f.header.file_name.time_stamp = date + "T00:00:00"
    f.header.file_name.author = ("x3d.loom synth_tower.py",)
    f.header.file_name.organization = ("synthetic",)
    f.header.file_name.preprocessor_version = "ifcopenshell " + ifcopenshell.version
    f.header.file_name.originating_system = "x3d.loom ifc-revisions"
    f.header.file_name.authorization = "none"
    f.header.file_description.description = (f"ViewDefinition [DesignTransferView]; revision {rev}",)

    P = lambda *c: f.createIfcCartesianPoint([float(v) for v in c])  # noqa: E731
    Dn = lambda *c: f.createIfcDirection([float(v) for v in c])  # noqa: E731
    origin3 = f.createIfcAxis2Placement3D(P(0, 0, 0), Dn(0, 0, 1), Dn(1, 0, 0))
    ctx = f.createIfcGeometricRepresentationContext(None, "Model", 3, 1.0e-5, origin3, Dn(0, 1))
    body = f.createIfcGeometricRepresentationSubContext("Body", "Model", None, None, None, None, ctx, None,
                                                        "MODEL_VIEW", None)
    units = f.createIfcUnitAssignment([
        f.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE"),
        f.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE"),
        f.createIfcSIUnit(None, "VOLUMEUNIT", None, "CUBIC_METRE"),
        f.createIfcSIUnit(None, "PLANEANGLEUNIT", None, "RADIAN")])
    proj = f.createIfcProject(gid("project"), None, "Drillfield Tower", f"{title} ({rev}, {date})", None, None,
                              None, [ctx], units)
    # georeference: IfcMapConversion from the model origin to UTM 17N
    from pyproj import Transformer
    e, n = Transformer.from_crs("EPSG:4326", f"EPSG:{SITE['epsg']}", always_xy=True).transform(SITE["lon"], SITE["lat"])
    crs = f.createIfcProjectedCRS(f"EPSG:{SITE['epsg']}", "WGS 84 / UTM zone 17N", "WGS84", "EGM96", "UTM",
                                  SITE["zone"], f.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE"))
    f.createIfcMapConversion(ctx, crs, round(e, 3), round(n, 3), SITE["ortho"], 1.0, 0.0, 1.0)

    def dms(v):
        a = abs(v)
        d, m = int(a), int((a * 60) % 60)
        sec = (a * 3600) % 60
        sg = -1 if v < 0 else 1
        return [sg * d, sg * m, sg * int(sec), sg * int(round((sec - int(sec)) * 1e6))]

    site_pl = f.createIfcLocalPlacement(None, origin3)
    site = f.createIfcSite(gid("site"), None, "Drillfield", SITE["note"], None, site_pl, None, None, "ELEMENT",
                           dms(SITE["lat"]), dms(SITE["lon"]), SITE["ortho"], None, None)
    bld_pl = f.createIfcLocalPlacement(site_pl, origin3)
    bld = f.createIfcBuilding(gid("building"), None, "Drillfield Tower", "Hypothetical multi-family residential",
                              None, bld_pl, None, None, "ELEMENT", None, None, None)
    f.createIfcRelAggregates(gid("rel/project-site"), None, None, None, proj, [site])
    f.createIfcRelAggregates(gid("rel/site-building"), None, None, None, site, [bld])

    els = elements(s)
    storeys, st_pl = [], {}
    for l in range(s["storeys"] + 1):
        sk = f"L{l:02d}" if l < s["storeys"] else "RF"
        z = storey_z(l)
        pl = f.createIfcLocalPlacement(bld_pl, f.createIfcAxis2Placement3D(P(0, 0, z), None, None))
        st = f.createIfcBuildingStorey(gid(f"storey/{sk}"), None, sk, "Roof" if sk == "RF" else f"Level {l}",
                                       None, pl, None, None, "ELEMENT", z)
        storeys.append(st)
        st_pl[l] = (st, pl, z)
    f.createIfcRelAggregates(gid("rel/building-storeys"), None, None, None, bld, storeys)

    mats = {m: f.createIfcMaterial(m, None, "synthetic") for m in MATERIALS}
    wtypes = {}
    for t, (w, h) in WINDOW_TYPES.items():
        wtypes[t] = f.createIfcWindowType(gid(f"type/{t}"), None, t, f"{w} x {h} m fixed", None, None, None, None,
                                          None, "WINDOW", "SINGLE_PANEL", False, None)
    by_storey, by_mat, by_type, spaces = {}, {}, {}, {}
    for r in els:
        st, pl, z = st_pl[r["storey"]]
        ox, oy, oz = r["origin"]
        lp = f.createIfcLocalPlacement(pl, f.createIfcAxis2Placement3D(P(ox, oy, oz - z), None, None))
        bx, by, bz = r["box"]
        # centred profile (Position unset) and the offset on the solid: ifc2x3d draws this as a native Extrusion
        prof = f.createIfcRectangleProfileDef("AREA", None, None, bx, by)
        solid = f.createIfcExtrudedAreaSolid(prof, f.createIfcAxis2Placement3D(P(bx / 2, by / 2, 0), None, None),
                                             Dn(0, 0, 1), bz)
        rep = f.createIfcShapeRepresentation(body, "Body", "SweptSolid", [solid])
        shape = f.createIfcProductDefinitionShape(None, None, [rep])
        cls = r["class"]
        common = dict(GlobalId=r["guid"], Name=r["name"], ObjectPlacement=lp, Representation=shape)
        if cls == "IfcSpace":
            ent = f.create_entity("IfcSpace", **common, CompositionType="ELEMENT", PredefinedType="SPACE",
                                  LongName=r["name"])
            spaces.setdefault(r["storey"], []).append(ent)
        else:
            kw = {}
            if r["predef"]:
                kw["PredefinedType"] = r["predef"]
            if r["object_type"]:
                kw["ObjectType"] = r["object_type"]
            if cls == "IfcWindow":
                kw.update(OverallHeight=r["box"][2], OverallWidth=max(r["box"][0], r["box"][1]),
                          PredefinedType="WINDOW")
            ent = f.create_entity(cls, **common, Tag=r["key"], **kw)
            by_storey.setdefault(r["storey"], []).append(ent)
        if r["material"]:
            by_mat.setdefault(r["material"], []).append(ent)
        if r["type"]:
            by_type.setdefault(r["type"], []).append(ent)
        for pname, props in r["psets"].items():
            vals = []
            for k, v in props.items():
                if isinstance(v, bool):
                    nv = f.createIfcBoolean(v)
                elif isinstance(v, int):
                    nv = f.createIfcInteger(v)
                elif isinstance(v, float):
                    nv = f.createIfcAreaMeasure(v) if k.endswith("Area") else f.createIfcReal(v)
                else:
                    nv = f.createIfcLabel(str(v))
                vals.append(f.createIfcPropertySingleValue(k, None, nv, None))
            ps = f.createIfcPropertySet(gid(f"pset/{r['key']}/{pname}"), None, pname, None, vals)
            f.createIfcRelDefinesByProperties(gid(f"rel/pset/{r['key']}/{pname}"), None, None, None, [ent], ps)
    for l, items in by_storey.items():
        st = st_pl[l][0]
        f.createIfcRelContainedInSpatialStructure(gid(f"rel/contain/{st.Name}"), None, None, None, items, st)
    for l, items in spaces.items():
        st = st_pl[l][0]
        f.createIfcRelAggregates(gid(f"rel/spaces/{st.Name}"), None, None, None, st, items)
    for m, items in by_mat.items():
        f.createIfcRelAssociatesMaterial(gid(f"rel/material/{m}"), None, None, None, items, mats[m])
    for t, items in by_type.items():
        f.createIfcRelDefinesByType(gid(f"rel/type/{t}"), None, None, None, items, wtypes[t])
    f.write(str(path))
    return {r["key"]: r for r in els}


# ---------------------------------------------------------------- the ledger

def expected_changes(a: dict, b: dict) -> list[dict]:
    """Element-level changes from state a's records to state b's, in the diff tool's vocabulary."""
    out = []
    for k in sorted(set(a) | set(b)):
        if k not in b:
            out.append({"key": k, "guid": a[k]["guid"], "kind": "removed"})
            continue
        if k not in a:
            out.append({"key": k, "guid": b[k]["guid"], "kind": "added"})
            continue
        x, y = a[k], b[k]
        if x["origin"] != y["origin"]:
            out.append({"key": k, "guid": y["guid"], "kind": "moved",
                        "delta": [round(q - p, 6) for p, q in zip(x["origin"], y["origin"])]})
        if x["box"] != y["box"]:
            out.append({"key": k, "guid": y["guid"], "kind": "reshaped", "before": x["box"], "after": y["box"]})
        if x["type"] != y["type"]:
            out.append({"key": k, "guid": y["guid"], "kind": "retyped", "before": x["type"], "after": y["type"]})
        if x["material"] != y["material"]:
            out.append({"key": k, "guid": y["guid"], "kind": "material", "before": x["material"], "after": y["material"]})
        if x["psets"] != y["psets"]:
            out.append({"key": k, "guid": y["guid"], "kind": "property"})
        if x["name"] != y["name"]:
            out.append({"key": k, "guid": y["guid"], "kind": "renamed"})
    return out


def main(out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    state, prev, ledger = base_state(), None, []
    for rev, date, title, orders in REVISIONS:
        before = copy.deepcopy(state)
        for _, _, fn in orders:
            fn(state)
        path = out_dir / f"{rev}.ifc"
        recs = write_ifc(state, rev, date, title, path)
        entry = {"revision": rev, "date": date, "title": title,
                 "orders": [{"id": i, "summary": t} for i, t, _ in orders],
                 "file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                 "elements": len(recs), "storeys": state["storeys"],
                 "prev": ledger[-1]["sha256"] if ledger else None}
        if prev is not None:
            ch = expected_changes(prev, recs)
            entry["changes"] = ch
            entry["counts"] = {k: sum(1 for c in ch if c["kind"] == k) for k in sorted({c["kind"] for c in ch})}
        ledger.append(entry)
        prev = recs
        print(f"{rev} {date} {title}: {len(recs)} elements, {entry.get('counts', {})}")
        del before
    (out_dir / "ledger.json").write_text(json.dumps({
        "schema": "x3d.loom.ifc-revisions/1", "model": "Drillfield Tower (synthetic)",
        "generator": "synth_tower.py", "ifcopenshell": ifcopenshell.version,
        "note": "changes are derived from the design state; ifc_rev_diff.py checks them against the IFC files",
        "revisions": ledger}, indent=1) + "\n")
    (out_dir / "site.json").write_text(json.dumps(SITE, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "revisions")))
