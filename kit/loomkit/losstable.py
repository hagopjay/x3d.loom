"""Loss tables: one schema for what any bridge into or out of X3D carries, approximates, clamps or drops.

The Blender add-on found the unit first (x3d-blender-io: mapping table, loss receipt, planted faults). This module is
that unit with the Blender parts taken out, so an IFC, URDF, glTF or splat bridge is a table to fill, not a new tool:

  table     ``loom.loss-table/1``: one row per source property, in one of five classes, with a fidelity level
  coverage  every property a real run met has a row, and every field the bridge wrote is claimed by a writing row
  matrix    rows counted by fidelity level (F0 to F6) and class: the bridge's capability-and-loss matrix
  receipt   ``loom.loss-receipt/1``: what one conversion lost, hashed, chained to the receipt it came in with
  plants    planted faults the gate must reject with the intended code; a plant that passes is SURVIVING_CONTROL

Classes (x3d-blender-io's, unchanged): carried, approximated, clamped, dropped, editor_only. ``refused: true`` on a
dropped row means the bridge stops on it instead of losing it quietly (URDF planar joints, non-STL meshes).

Fidelity levels (the second Arena review's F0 to F6): F0 encoding, F1 structure and appearance, F2 domain semantics,
F3 behaviour, F4 dynamics, F5 evidence and provenance, F6 live distributed state. A row may carry ``levels`` when its
class differs by level, for example URDF joint limits: carried as Metadata at F2, not enforced by an X3D runtime at F3.

Standard library only. Every decision raises GateError with a stable code (survives ``python -O``).
"""
from __future__ import annotations

import copy
import fnmatch
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

from .core import GateError, need

TABLE_SCHEMA = "loom.loss-table/1"
RECEIPT_SCHEMA = "loom.loss-receipt/1"
CLASSES = ("carried", "approximated", "clamped", "dropped", "editor_only")
WRITING = ("carried", "approximated", "clamped")
LOSSES = ("dropped", "approximated", "clamped")
GRADES = ("Confirmed", "Likely", "Suspected")
LEVELS = ("F0", "F1", "F2", "F3", "F4", "F5", "F6")
LEVEL_NAMES = {"F0": "encoding", "F1": "structure and appearance", "F2": "domain semantics", "F3": "behaviour",
               "F4": "dynamics", "F5": "evidence and provenance", "F6": "live distributed state"}
RULES = ("neq", "gt", "lt", "always")
PLANT_OPS = ("drop_row", "reclass", "untarget", "unlisted_write", "unlisted_source", "drop_level", "unrefuse")


def _canon(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sha256(obj: Any) -> str:
    return hashlib.sha256(_canon(obj)).hexdigest()


def load(path: str | Path) -> dict:
    try:
        table = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GateError("TABLE_UNREADABLE", f"{path}: {exc}") from None
    check_table(table)
    return table


# ---------------------------------------------------------------- the table is well formed

def _row_classes(row: dict) -> dict[str, str]:
    """Level -> class for one row: its own ``level`` with its ``class``, overridden or extended by ``levels``."""
    out = {row["level"]: row["class"]} if row.get("level") else {}
    out.update(row.get("levels") or {})
    return out


def check_table(table: dict) -> None:
    need(isinstance(table, dict) and table.get("schema") == TABLE_SCHEMA, "TABLE_SCHEMA", str(table.get("schema") if isinstance(table, dict) else type(table)))
    bridge = table.get("bridge") or {}
    need(bridge.get("source") and bridge.get("target"), "TABLE_BRIDGE", "bridge needs source and target")
    rows = table.get("rows")
    need(isinstance(rows, list) and rows, "TABLE_EMPTY", "no rows")
    seen: set[str] = set()
    for row in rows:
        rid = row.get("id")
        need(isinstance(rid, str) and rid, "ROW_ID", json.dumps(row)[:120])
        need(rid not in seen, "ROW_DUPLICATE", rid)
        seen.add(rid)
        _check_row(row, rid)
    for i, pat in enumerate(table.get("patterns") or []):
        need(isinstance(pat.get("match"), list) and pat["match"], "PATTERN_MATCH", f"patterns[{i}]")
        need(pat.get("class") in ("dropped", "editor_only"), "PATTERN_CLASS",
             f"patterns[{i}]: a pattern may only drop or ignore; a written field needs its own row")
        need(pat.get("grade") in GRADES, "ROW_GRADE", f"patterns[{i}]")
        need(pat.get("reason"), "ROW_REASON", f"patterns[{i}]")
        need(pat.get("level") in LEVELS, "ROW_LEVEL", f"patterns[{i}]: {pat.get('level')}")
    for i, x in enumerate(table.get("structural") or []):
        need(isinstance(x, str) or (x.get("target") and x.get("reason")), "STRUCTURAL_ENTRY",
             f"structural[{i}]: a string, or a target with the reason the bridge writes it without a source")
    for i, plant in enumerate(table.get("plants") or []):
        need(plant.get("op") in PLANT_OPS, "PLANT_OP", f"plants[{i}]: {plant.get('op')}")
        need(plant.get("expect"), "PLANT_EXPECT", f"plants[{i}]")


def _check_row(row: dict, rid: str) -> None:
    need(row.get("class") in CLASSES, "ROW_CLASS", f"{rid}: {row.get('class')}")
    need(row.get("grade") in GRADES, "ROW_GRADE", f"{rid}: {row.get('grade')}")
    need(row.get("reason"), "ROW_REASON", rid)
    need(row.get("level") in LEVELS, "ROW_LEVEL", f"{rid}: {row.get('level')}")
    for level, cls in (row.get("levels") or {}).items():
        need(level in LEVELS, "ROW_LEVEL", f"{rid}: levels.{level}")
        need(cls in CLASSES, "ROW_CLASS", f"{rid}: levels.{level}={cls}")
    writes = row["class"] in WRITING
    need(bool(row.get("target")) == writes, "ROW_TARGET",
         f"{rid}: {row['class']} {'needs' if writes else 'must not have'} a target field")
    need(row["class"] != "clamped" or row.get("limit") is not None, "ROW_LIMIT", f"{rid}: clamped needs its limit")
    need(not row.get("refused") or row["class"] == "dropped", "ROW_REFUSED", f"{rid}: only a dropped row can be refused")
    rule = row.get("receipt")
    if rule is not None:
        need(rule.get("kind") in RULES, "ROW_RULE", f"{rid}: {rule.get('kind')}")
        need(row["class"] in LOSSES, "ROW_RULE", f"{rid}: a receipt rule records a loss; {row['class']} loses nothing")


# ---------------------------------------------------------------- coverage against a real run

def classify(table: dict, source_id: str) -> dict | None:
    for row in table["rows"]:
        if row["id"] == source_id:
            return row
    for pat in table.get("patterns") or []:
        if any(fnmatch.fnmatchcase(source_id, m) for m in pat["match"]):
            return pat
    return None


def coverage(table: dict, observed: dict) -> dict:
    """``observed`` = {"source": ids a run met, "target": fields it wrote}. Raises on the first kind of gap found
    (all gaps of that kind listed); returns counts when every observed property and every written field is claimed."""
    sources = sorted(set(observed.get("source") or []))
    targets = sorted(set(observed.get("target") or []))
    structural = {x if isinstance(x, str) else x["target"] for x in table.get("structural") or []}
    unmapped = [s for s in sources if classify(table, s) is None]
    need(not unmapped, "UNMAPPED_SOURCE", f"{len(unmapped)} with no row: {', '.join(unmapped[:8])}")
    claimed: set[str] = set()
    for row in table["rows"]:
        if row["class"] in WRITING:
            claimed.update(row["target"] if isinstance(row["target"], list) else [row["target"]])
    undeclared = [t for t in targets if t not in claimed and t not in structural
                  and not any(fnmatch.fnmatchcase(t, c) for c in claimed if "*" in c)]
    need(not undeclared, "UNDECLARED_WRITE", f"{len(undeclared)} written with no row: {', '.join(undeclared[:8])}")
    refused = [s for s in sources if (classify(table, s) or {}).get("refused") and s not in set(observed.get("refused") or [])]
    need(not refused, "REFUSAL_NOT_SEEN", f"the run met {', '.join(refused[:8])} but did not refuse it")
    rows_hit = {s: classify(table, s) for s in sources}
    return {"sources": len(sources), "targets": len(targets),
            "by_class": {c: sum(1 for r in rows_hit.values() if r["class"] == c) for c in CLASSES}}


def matrix(table: dict) -> dict:
    """Rows (and pattern globs) counted by level and class: the bridge's F0 to F6 capability-and-loss matrix."""
    out = {lv: {c: 0 for c in CLASSES} for lv in LEVELS}
    for row in table["rows"]:
        for lv, cls in _row_classes(row).items():
            out[lv][cls] += 1
    for pat in table.get("patterns") or []:
        out[pat["level"]][pat["class"]] += len(pat["match"])
    return {lv: counts for lv, counts in out.items() if any(counts.values())}


# ---------------------------------------------------------------- the receipt

def _num(x: Any) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _fires(rule: dict, value: Any, owner: dict, row_id: str) -> bool:
    """Whether a receipt rule records a loss for this owner. ``when`` = {"prop", "in"} limits the rule to owners whose
    sibling property (same group as the row, ``group:prop``) is in the list; ``unless_custom`` names an owner flag
    that means the import kept the file's own value, so nothing is lost."""
    if rule.get("unless_custom") and rule["unless_custom"] in (owner.get("custom") or {}):
        return False
    when = rule.get("when")
    if when is not None:
        group = row_id.split(":", 1)[0] if ":" in row_id else ""
        prop = when["prop"] if ":" in when["prop"] or not group else f"{group}:{when['prop']}"
        if (owner.get("values") or {}).get(prop) not in when.get("in", ()):
            return False
    kind = rule["kind"]
    if kind == "always":
        return True
    if value is None:
        return False
    if value == "linked":
        return True                     # a texture or node drives an input the bridge does not write
    if kind in ("gt", "lt"):
        v, limit = _num(value), _num(rule.get("value"))
        if v is None or limit is None:
            return False
        return v > limit + 1e-9 if kind == "gt" else v < limit - 1e-9
    neutral = rule.get("neutral")
    if isinstance(value, (list, tuple)):
        if not isinstance(neutral, (list, tuple)) or len(neutral) != len(value):
            return True
        return any(_num(a) is None or _num(b) is None or abs(_num(a) - _num(b)) > 1e-6 for a, b in zip(value, neutral))
    if isinstance(value, float) or isinstance(neutral, float):
        a, b = _num(value), _num(neutral)
        return a is None or b is None or abs(a - b) > 1e-6
    return value != neutral


def evaluate(table: dict, owners: Iterable[dict]) -> list[dict]:
    """``owners`` = [{"locus": {...}, "values": {source_id: value}, "custom": {...}}]: one per converted thing (a
    datablock, a link, an IFC product). Returns one entry per receipt rule that fires, in table order then owner order."""
    entries = []
    owners = list(owners)
    for row in table["rows"]:
        rule = row.get("receipt")
        if not rule:
            continue
        for owner in owners:
            values = owner.get("values") or {}
            if row["id"] not in values:          # the owner has no such property: nothing to lose
                continue
            value = values.get(row["id"])
            if _fires(rule, value, owner, row["id"]):
                e = {"kind": row["class"], "row": row["id"], "locus": owner.get("locus") or {}, "value": value,
                     "reason": row["reason"], "level": row["level"]}
                if row.get("limit") is not None:
                    e["limit"] = row["limit"]
                entries.append(e)
    return entries


def totals(entries: list[dict]) -> dict:
    return {k: sum(1 for e in entries if e["kind"] == k) for k in LOSSES}


def head_line(table: dict, entries: list[dict]) -> str:
    """One line for a file's head (an X3D meta content, a comment): depends on content only, never time or host."""
    t = totals(entries)
    return (f"{table['bridge']['source']}->{table['bridge']['target']} loss-receipt/1 sha256={sha256(entries)[:16]} "
            f"dropped={t['dropped']} approximated={t['approximated']} clamped={t['clamped']}")


def receipt(table: dict, entries: list[dict], *, subject: dict, prev: str | None = None) -> dict:
    body = {"schema": RECEIPT_SCHEMA, "bridge": table["bridge"], "table_sha256": sha256(table),
            "subject": subject, "entries": entries, "totals": totals(entries), "prev": prev}
    return {**body, "sha256": sha256(body)}


def verify_receipt(rec: dict, table: dict | None = None) -> None:
    need(rec.get("schema") == RECEIPT_SCHEMA, "RECEIPT_SCHEMA", str(rec.get("schema")))
    body = {k: v for k, v in rec.items() if k != "sha256"}
    need(sha256(body) == rec.get("sha256"), "RECEIPT_TAMPERED", "entries, totals or chain changed after it was written")
    need(totals(rec["entries"]) == rec["totals"], "RECEIPT_TOTALS", json.dumps(rec["totals"]))
    if table is not None:
        need(sha256(table) == rec["table_sha256"], "RECEIPT_TABLE_DRIFT", "the table changed since this receipt")


# ---------------------------------------------------------------- planted faults

def _apply(table: dict, observed: dict, plant: dict) -> tuple[dict, dict]:
    t, o = copy.deepcopy(table), copy.deepcopy(observed)
    op, rid = plant["op"], plant.get("row")
    row = next((r for r in t["rows"] if r["id"] == rid), None) if rid else None
    if op in ("drop_row", "reclass", "untarget", "drop_level"):
        need(row is not None, "PLANT_ROW_MISSING", f"{plant.get('name')}: {rid}")
    if op == "drop_row":
        t["rows"].remove(row)
    elif op == "reclass":
        row["class"] = plant["to"]
    elif op == "untarget":
        row.pop("target", None)
    elif op == "drop_level":
        row.pop("level", None)
    elif op == "unlisted_write":
        o.setdefault("target", []).append(plant["field"])
    elif op == "unlisted_source":
        o.setdefault("source", []).append(plant["source"])
    elif op == "unrefuse":                      # the bridge met it and carried on: a silent drop
        o["refused"] = [x for x in o.get("refused") or [] if x != plant["source"]]
    return t, o


def default_plants(table: dict, observed: dict) -> list[dict]:
    """Three plants every table gets: a met property loses its row, a written field loses its claim, a row breaks the
    class vocabulary. Deterministic: the first observed source with an exact row, the first claimed written field."""
    exact = {r["id"]: r for r in table["rows"]}
    src = next((s for s in sorted(observed.get("source") or []) if s in exact), None)
    plants = [{"name": "unknown-class", "op": "reclass", "row": table["rows"][0]["id"], "to": "lost", "expect": "ROW_CLASS"},
              {"name": "unlisted-write", "op": "unlisted_write", "field": "PlantedNode.plantedField", "expect": "UNDECLARED_WRITE"}]
    if src:
        plants.insert(0, {"name": f"forget-{src}", "op": "drop_row", "row": src, "expect": "UNMAPPED_SOURCE"})
    return plants


def run_plants(table: dict, observed: dict) -> list[dict]:
    """Apply each plant (the table's own, then the defaults) and require the gate to reject it with the intended
    code. Any other code, or no rejection, is a surviving control."""
    results = []
    for plant in list(table.get("plants") or []) + default_plants(table, observed):
        t, o = _apply(table, observed, plant)
        try:
            check_table(t)
            coverage(t, o)
            got = None
        except GateError as e:
            got = e.code
        need(got == plant["expect"], "SURVIVING_CONTROL",
             f"{plant.get('name', plant['op'])}: expected {plant['expect']}, got {got or 'a pass'}")
        results.append({"name": plant.get("name", plant["op"]), "op": plant["op"], "caught": got})
    return results


def gate(table: dict, observed: dict) -> dict:
    """The whole check: table well formed, run covered, every plant caught. Returns the witness measurements."""
    check_table(table)
    cov = coverage(table, observed)
    plants = run_plants(table, observed)
    return {"bridge": table["bridge"], "rows": len(table["rows"]), "patterns": len(table.get("patterns") or []),
            "coverage": cov, "matrix": matrix(table), "plants": plants, "table_sha256": sha256(table)}
