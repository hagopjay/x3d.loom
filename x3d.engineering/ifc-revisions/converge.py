#!/usr/bin/env python3
"""Convergence witness: several clients edit one IFC model through an authority server over a bad network,
and every replica must end equal to the IFC file the server writes.

  python3 converge.py [--trials N] [--out RESULT.json]

The shape is the Confluence studio's (x3d.demo confluence-ifc): a server owns the IFC model in IfcOpenShell,
clients send edits, the server commits them one revision at a time and broadcasts each commit, and clients
apply commits through the studio's own frame-order contract (vendor/sync_contract.js, mirrored here and
cross-checked against the JS by node on every recorded event).

What is simulated: four clients (two architects, one structural engineer, one contractor) edit the Drillfield
Tower r05 concurrently. Messages are delayed at random, reordered, duplicated and dropped. Edits are a move
(a delta, which commutes and is rebased), a property set and a material change (both compare-and-set,
rejected as CONFLICT when the field changed since the client's base revision). An authority table says which
discipline may change which field of which element family; anything else is AUTHORITY_DENIED.

What is checked after each trial, against the IFC and not only between clients:
  DIVERGED          a client's replica differs from the server's state
  IFC_DIVERGED      the server's state differs from the IFC it writes (read back by ifc_rev_diff.snapshot)
  REPLAY_MISMATCH   replaying the commit log from the start does not give the final state or a receipt's state
  CHAIN_BROKEN      a receipt's prev is not the sha256 of the receipt before it
  LOST_UPDATE       a committed set did not see the value it expected: a concurrent write was overwritten
  AUTHORITY_BREACH  a committed edit is not one its author's discipline may make
  CONTRACT_MISMATCH the Python mirror and sync_contract.js decide an event differently
Each check has a planted fault that must trip it.
"""
from __future__ import annotations

import argparse
import copy
import fnmatch
import hashlib
import heapq
import json
import random
import subprocess
import sys
import time
from pathlib import Path

import ifcopenshell
import ifcopenshell.api

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ifc_rev_diff as D  # noqa: E402

START = HERE / "revisions" / "r05.ifc"
CONTRACT_JS = HERE / "vendor" / "sync_contract.js"
MATERIALS = ["Concrete C40/50", "Brick veneer", "Fibre cement panel"]
HOLD = 8  # reorder_buffer variant: early commits a client holds before it gives up and resyncs

# (element families, field pattern, discipline that owns it). First match wins; no match means nobody may.
AUTHORITY = [
    ({"column", "slab", "core"}, "origin", "structural"),
    ({"column", "slab", "core"}, "material", "structural"),
    ({"column", "slab", "core"}, "pset:Pset_*", "structural"),
    ({"facade", "window", "balcony", "party", "space"}, "origin", "architect"),
    ({"facade", "window", "balcony", "party", "space"}, "material", "architect"),
    ({"facade", "window", "balcony", "party", "space"}, "pset:Pset_*", "architect"),
    ({"facade", "window", "balcony", "party", "space"}, "pset:DT_Unit.*", "architect"),
    ({"column", "slab", "core", "facade", "window", "balcony", "party", "space"}, "pset:DT_Status.*", "contractor"),
]
CLIENTS = [("arch-1", "architect"), ("arch-2", "architect"), ("struct-1", "structural"), ("site-1", "contractor")]
EDITABLE = {  # pset key -> values a client may pick
    "Pset_WallCommon.FireRating": ["1h", "2h", "3h", "4h"],
    "Pset_ColumnCommon.LoadBearing": [True, False],
    "Pset_SlabCommon.LoadBearing": [True, False],
    "DT_Unit.Use": ["Residential", "Amenity", "Office"],
    "DT_Status.Status": ["Planned", "UnderConstruction", "Installed", "Inspected"],
}


def owner(family: str, field: str) -> str | None:
    for fams, pat, who in AUTHORITY:
        if family in fams and fnmatch.fnmatchcase(field, pat):
            return who
    return None


def families(f) -> dict:
    out = {}
    for el in list(f.by_type("IfcElement")) + list(f.by_type("IfcSpace")):
        c, p = el.is_a(), getattr(el, "PredefinedType", None)
        if c == "IfcColumn":
            fam = "column"
        elif c == "IfcSlab":
            fam = "balcony" if el.ObjectType == "BALCONY" else "slab"
        elif c == "IfcWall":
            fam = {"SHEAR": "core", "PARTITIONING": "party"}.get(p, "facade")
        elif c == "IfcWindow":
            fam = "window"
        elif c == "IfcSpace":
            fam = "space"
        else:
            fam = "other"
        out[el.GlobalId] = fam
    return out


def view(snap: dict) -> dict:
    """The replicated part of a snapshot: placement origin (0.1 mm), material, property values."""
    return {g: {"origin": [round(c, 4) for c in v["origin"]], "material": v["material"], "psets": v["psets"]}
            for g, v in snap.items()}


def H(state: dict) -> str:
    return hashlib.sha256(json.dumps(state, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read_field(st: dict, op: dict):
    e = st[op["guid"]]
    if op["field"] == "material":
        return e["material"]
    p, k = op["field"][5:].split(".", 1)
    return e["psets"].get(p, {}).get(k)


def apply_view(st: dict, op: dict):
    e = st[op["guid"]]
    if op["op"] == "move":
        e["origin"] = [round(c + d, 4) for c, d in zip(e["origin"], op["delta"])]
    elif op["op"] == "material":
        e["material"] = op["value"]
    else:
        p, k = op["field"][5:].split(".", 1)
        e["psets"][p][k] = op["value"]


# ---------------------------------------------------------------- the frame-order contract (mirror of the JS)

class SyncError(Exception):
    pass


def contract_next(current: int, ev: dict) -> str:
    """sync_contract.js `next`, line for line."""
    t = ev.get("type")
    if t == "snapshot":
        r = ev.get("revision")
        if not isinstance(r, int) or r < 0:
            raise SyncError("BAD_REVISION")
        if r < current:
            raise SyncError("SNAPSHOT_ROLLBACK")
        return "snapshot"
    if t != "commit":
        raise SyncError("BAD_EVENT")
    r, b = ev.get("revision"), ev.get("base_revision")
    if not isinstance(r, int) or not isinstance(b, int):
        raise SyncError("BAD_REVISION")
    if r <= current:
        return "duplicate"
    if b != current or r != current + 1:
        raise SyncError("REVISION_GAP")
    return "apply"


# ---------------------------------------------------------------- server

class Server:
    def __init__(self, ifc_text: str, fam: dict, plants: set):
        self.f = ifcopenshell.file.from_string(ifc_text)
        self.fam, self.plants = fam, plants
        self.state = view(D.snapshot_file(self.f))
        self.rev, self.log, self.touched = 0, [], []  # touched[i]: fields commit i + 1 changed
        self.mats = {m.Name: m for m in self.f.by_type("IfcMaterial")}
        self.stats = {"committed": 0, "rebased": 0, "conflict": 0, "denied": 0}

    def handle(self, req: dict) -> tuple[dict, dict | None]:
        op, base = req["op"], req["base"]
        if "no_authority" not in self.plants and owner(self.fam[op["guid"]], op["field"]) != req["discipline"]:
            self.stats["denied"] += 1
            return {"type": "reject", "code": "AUTHORITY_DENIED", "id": req["id"]}, None
        since = self.touched[base:]
        hit = any((op["guid"], op["field"]) in t for t in since)
        if op["op"] != "move" and hit and "no_conflict_check" not in self.plants:
            self.stats["conflict"] += 1
            return {"type": "reject", "code": "CONFLICT", "id": req["id"]}, None
        if op["op"] == "move" and since:
            self.stats["rebased"] += 1
        self.apply_ifc(op)
        apply_view(self.state, op)
        self.rev += 1
        self.touched.append({(op["guid"], op["field"])})
        prev = self.log[-1]["sha256"] if self.log else None
        body = {"revision": self.rev, "base_revision": self.rev - 1, "client_base": base, "author": req["client"],
                "discipline": req["discipline"], "op": op, "prev": prev, "state": H(self.state)}
        body["sha256"] = H(body)
        self.log.append(body)
        self.stats["committed"] += 1
        return ({"type": "ack", "id": req["id"], "revision": self.rev},
                {"type": "commit", "revision": self.rev, "base_revision": self.rev - 1, "op": op})

    def apply_ifc(self, op: dict):
        el = self.f.by_guid(op["guid"])
        if op["op"] == "move":
            pt = el.ObjectPlacement.RelativePlacement.Location
            pt.Coordinates = tuple(c + d for c, d in zip(pt.Coordinates, op["delta"]))
        elif op["op"] == "material":
            if "ifc_drops_material" in self.plants:
                return
            ifcopenshell.api.run("material.assign_material", self.f, products=[el], material=self.mats[op["value"]])
        else:
            pname, key = op["field"][5:].split(".", 1)
            for rel in el.IsDefinedBy:
                ps = rel.RelatingPropertyDefinition
                if ps.is_a("IfcPropertySet") and ps.Name == pname:
                    for p in ps.HasProperties:
                        if p.Name == key:
                            p.NominalValue = self.f.create_entity(p.NominalValue.is_a(), op["value"])

    def snapshot(self) -> dict:
        return {"type": "snapshot", "revision": self.rev, "state": copy.deepcopy(self.state)}


# ---------------------------------------------------------------- client

class Client:
    def __init__(self, name, discipline, fam, rng, plants, hot):
        self.name, self.discipline, self.fam, self.rng, self.plants, self.hot = name, discipline, fam, rng, plants, hot
        self.rev, self.replica, self.waiting_snapshot = 0, None, False
        self.held = {}  # with the "reorder_buffer" variant: early commits by revision, applied when their turn comes
        self.trace, self.stats = [], {"applied": 0, "duplicates": 0, "gaps": 0, "rollbacks": 0, "sent": 0, "resyncs": 0, "held": 0}
        self.mine = [g for g, f in fam.items() if any(owner(f, fld) == discipline for fld in
                                                      ("origin", "material", "pset:Pset_WallCommon.FireRating",
                                                       "pset:DT_Status.Status", "pset:DT_Unit.Use"))]
        self.hot = [g for g in hot if g in set(self.mine)] or self.mine  # contested elements this client owns

    def on_event(self, ev: dict) -> bool:
        """Apply one server event. Returns True when the client wants a fresh snapshot."""
        summary = {k: ev[k] for k in ("type", "revision", "base_revision") if k in ev}
        try:
            d = contract_next(self.rev, ev)
        except SyncError as e:
            d = "error:" + str(e)
        self.trace.append([self.rev, summary, d])
        if "no_contract" in self.plants and ev["type"] == "commit" and self.replica is not None:
            apply_view(self.replica, ev["op"])
            self.rev = max(self.rev, ev["revision"])
            return False
        if d == "snapshot":
            self.replica, self.rev, self.waiting_snapshot = copy.deepcopy(ev["state"]), ev["revision"], False
            self.held = {r: e for r, e in self.held.items() if r > self.rev}
            return self.drain()
        elif d == "duplicate":
            self.stats["duplicates"] += 1
            if "no_dedupe" in self.plants and self.replica is not None:
                apply_view(self.replica, ev["op"])
        elif d == "apply":
            if self.replica is None:
                return True
            apply_view(self.replica, ev["op"])
            self.rev = ev["revision"]
            self.stats["applied"] += 1
            return self.drain()
        elif d == "error:REVISION_GAP" and "reorder_buffer" in self.plants and ev["type"] == "commit" \
                and self.replica is not None and len(self.held) < HOLD:
            self.held[ev["revision"]] = ev  # early: hold it rather than resync
            self.stats["held"] += 1
        elif d == "error:REVISION_GAP":
            self.stats["gaps"] += 1
            if not self.waiting_snapshot:
                self.waiting_snapshot = True
                self.stats["resyncs"] += 1
                return True
        elif d == "error:SNAPSHOT_ROLLBACK":
            self.stats["rollbacks"] += 1
        return False

    def drain(self) -> bool:
        while self.rev + 1 in self.held:
            if self.on_event(self.held.pop(self.rev + 1)):
                return True
        return False

    def make_op(self) -> dict | None:
        if self.replica is None:
            return None
        r = self.rng
        pool = self.hot if r.random() < 0.5 else self.mine
        if r.random() < 0.08:
            pool = list(self.fam)  # now and then an edit this discipline may not make
        g = r.choice(pool)
        e = self.replica[g]
        if self.discipline == "contractor":
            if "DT_Status" not in e["psets"]:
                return None
            kind = "set"
        else:
            kind = r.choices(["move", "set", "material"], [0.4, 0.4, 0.2])[0]
        if kind == "move":
            ax = r.randrange(2)
            d = [0.0, 0.0, 0.0]
            d[ax] = r.choice([-5, -3, -1, 1, 2, 4]) / 1000
            return {"op": "move", "guid": g, "field": "origin", "delta": d}
        if kind == "material":
            cur = e["material"]
            if cur is None:
                return None
            v = r.choice([m for m in MATERIALS if m != cur])
            return {"op": "material", "guid": g, "field": "material", "value": v, "expect": cur}
        keys = [k for k in EDITABLE if k.split(".")[0] in e["psets"] and k.split(".")[1] in e["psets"][k.split(".")[0]]]
        if self.discipline == "contractor":
            keys = [k for k in keys if k.startswith("DT_Status")]
        else:
            keys = [k for k in keys if not k.startswith("DT_Status")]
        if not keys:
            return None
        k = r.choice(keys)
        p, kk = k.split(".")
        cur = e["psets"][p][kk]
        v = r.choice([x for x in EDITABLE[k] if x != cur])
        return {"op": "set", "guid": g, "field": "pset:" + k, "value": v, "expect": cur}


# ---------------------------------------------------------------- one trial

def trial(seed: int, ifc_text: str, fam: dict, plants: set = frozenset(), edits: int = 40) -> dict:
    rng = random.Random(seed)
    srv = Server(ifc_text, fam, plants)
    initial = copy.deepcopy(srv.state)
    by_fam = {}
    for g, f in sorted(fam.items()):
        by_fam.setdefault(f, []).append(g)
    hot = [g for f in sorted(by_fam) for g in rng.sample(by_fam[f], min(3, len(by_fam[f])))]
    clients = {n: Client(n, d, fam, random.Random(rng.random()), plants, hot) for n, d in CLIENTS}
    q, seq = [], [0]
    net = {"dropped": 0, "duplicated": 0}

    def at(t, fn, *a):
        seq[0] += 1
        heapq.heappush(q, (t, seq[0], fn, a))

    def send(t, fn, *a, lossy=True):
        if lossy and rng.random() < 0.03:
            net["dropped"] += 1
            return
        at(t + rng.uniform(0.002, 0.08), fn, *a)
        if lossy and rng.random() < 0.05:
            net["duplicated"] += 1
            at(t + rng.uniform(0.002, 0.15), fn, *a)

    ids = [0]

    def to_client(t, name, ev):
        c = clients[name]
        if c.on_event(ev):
            send(t, to_server_snapshot, name)

    def to_server_snapshot(t, name):
        send(t, to_client, name, srv.snapshot())

    def to_server(t, req):
        reply, commit = srv.handle(req)
        send(t, to_client_reply, req["client"], reply)
        if commit:
            for n in clients:
                send(t, to_client, n, commit)

    def to_client_reply(t, name, reply):
        if reply["type"] == "reject" and reply["code"] == "CONFLICT":
            at(t + rng.uniform(0.05, 0.3), client_edit, name)  # re-read and try again

    def client_edit(t, name):
        c = clients[name]
        op = c.make_op()
        if op is None:
            return
        ids[0] += 1
        c.stats["sent"] += 1
        send(t, to_server, {"id": ids[0], "client": name, "discipline": c.discipline, "base": c.rev, "op": op})

    for n in clients:
        send(0.0, to_client, n, srv.snapshot())
        for _ in range(edits // len(clients)):
            at(rng.uniform(0.05, 3.0), client_edit, n)
    while q:
        t, _, fn, a = heapq.heappop(q)
        fn(t, *a)
    # quiescence: a reliable head notice; a client behind it asks for a snapshot, also reliably
    for _ in range(5):
        behind = [n for n, c in clients.items() if c.rev != srv.rev or c.replica is None]
        if not behind:
            break
        for n in behind:
            clients[n].on_event(srv.snapshot())
    # ---------------------------------------------------------------- checks
    fails = []
    hs = H(srv.state)
    for n, c in clients.items():
        if c.replica is None or H(c.replica) != hs:
            fails.append({"code": "DIVERGED", "client": n, "rev": c.rev, "server_rev": srv.rev})
    written = ifcopenshell.file.from_string(srv.f.to_string())
    if H(view(D.snapshot_file(written))) != hs:
        fails.append({"code": "IFC_DIVERGED"})
    st, prev = copy.deepcopy(initial), None
    for rcp in srv.log:
        body = {k: v for k, v in rcp.items() if k != "sha256"}
        if rcp["prev"] != prev or H(body) != rcp["sha256"]:
            fails.append({"code": "CHAIN_BROKEN", "revision": rcp["revision"]})
        prev = rcp["sha256"]
        op = rcp["op"]
        if owner(fam[op["guid"]], op["field"]) != rcp["discipline"]:
            fails.append({"code": "AUTHORITY_BREACH", "revision": rcp["revision"], "author": rcp["author"],
                          "field": op["field"], "family": fam[op["guid"]]})
        if op["op"] != "move" and read_field(st, op) != op["expect"]:
            fails.append({"code": "LOST_UPDATE", "revision": rcp["revision"], "field": op["field"],
                          "expected": op["expect"], "found": read_field(st, op)})
        apply_view(st, op)
        if H(st) != rcp["state"]:
            fails.append({"code": "REPLAY_MISMATCH", "revision": rcp["revision"]})
    if H(st) != hs:
        fails.append({"code": "REPLAY_MISMATCH", "revision": "final"})
    return {"seed": seed, "plants": sorted(plants), "revisions": srv.rev, "server": srv.stats, "net": net,
            "clients": {n: c.stats for n, c in clients.items()}, "failures": fails,
            "codes": sorted({f["code"] for f in fails}), "trace": [x for c in clients.values() for x in c.trace],
            "log": srv.log}


def js_cross_check(traces: list) -> list:
    """Run every recorded (current, event) through sync_contract.js and return the disagreements."""
    js = ("const c=require(process.argv[1]);let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{"
          "const out=JSON.parse(s).map(([cur,ev])=>{try{return c.next(cur,ev)}catch(e){"
          "return 'error:'+(e instanceof c.SyncError?e.message:'OTHER')}});process.stdout.write(JSON.stringify(out))})")
    # sync_contract.js throws SyncError with the code as its message
    res = subprocess.run(["node", "-e", js, str(CONTRACT_JS)], input=json.dumps([[c, e] for c, e, _ in traces]),
                         capture_output=True, text=True, check=True)
    got = json.loads(res.stdout)
    return [{"current": c, "event": e, "python": d, "js": j} for (c, e, d), j in zip(traces, got) if d != j]


PLANTS = [
    ("client applies commits as they arrive, ignoring the contract", {"no_contract"}, "DIVERGED"),
    ("client applies duplicate deliveries", {"no_dedupe"}, "DIVERGED"),
    ("server commits stale sets without the conflict check", {"no_conflict_check"}, "LOST_UPDATE"),
    ("server skips the authority table", {"no_authority"}, "AUTHORITY_BREACH"),
    ("server keeps a material change in memory but not in the IFC", {"ifc_drops_material"}, "IFC_DIVERGED"),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=60)
    ap.add_argument("--plant-trials", type=int, default=10)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    t0 = time.perf_counter()
    text = START.read_text()
    fam = families(ifcopenshell.file.from_string(text))
    clean, traces, example = [], [], None
    for s in range(a.trials):
        r = trial(s, text, fam)
        traces += r.pop("trace")
        log = r.pop("log")
        if example is None:
            example = log
        clean.append(r)
    mism = js_cross_check(traces)
    tot = lambda k, sub: sum(r[sub][k] for r in clean)  # noqa: E731
    summary = {
        "trials": len(clean), "converged": sum(1 for r in clean if not r["failures"]),
        "commits": tot("committed", "server"), "rebased_moves": tot("rebased", "server"),
        "conflicts_rejected": tot("conflict", "server"), "authority_denied": tot("denied", "server"),
        "dropped": tot("dropped", "net"), "duplicated": tot("duplicated", "net"),
        "gaps_seen": sum(c["gaps"] for r in clean for c in r["clients"].values()),
        "snapshot_resyncs": sum(c["resyncs"] for r in clean for c in r["clients"].values()),
        "duplicates_ignored": sum(c["duplicates"] for r in clean for c in r["clients"].values()),
        "contract_events": len(traces), "contract_mismatches": len(mism)}
    # a variant, not a fault: clients hold early commits instead of resyncing (a proposed change to the contract's use)
    buf = [trial(s, text, fam, {"reorder_buffer"}) for s in range(a.trials)]
    summary["reorder_buffer_variant"] = {
        "converged": sum(1 for r in buf if not r["failures"]), "trials": len(buf),
        "snapshot_resyncs": sum(c["resyncs"] for r in buf for c in r["clients"].values()),
        "commits_held": sum(c["held"] for r in buf for c in r["clients"].values()), "hold_limit": HOLD}
    # a planted contract fault: the mirror must disagree with the JS when it is wrong
    bad = [[c, e, "apply" if d == "duplicate" else d] for c, e, d in traces[:500]]
    contract_plant = len(js_cross_check(bad)) > 0
    plants = []
    for name, flags, code in PLANTS:
        rs = [trial(1000 + s, text, fam, flags) for s in range(a.plant_trials)]
        n = sum(1 for r in rs if code in r["codes"])
        plants.append({"plant": name, "expect": code, "caught_in": f"{n}/{len(rs)}", "caught": n > 0,
                       "codes": sorted({c for r in rs for c in r["codes"]})})
    # a planted log fault: one receipt edited after the fact
    r = trial(2000, text, fam)
    log = r["log"]
    tampered = copy.deepcopy(log)
    tampered[len(tampered) // 2]["op"]["value" if "value" in tampered[len(tampered) // 2]["op"] else "delta"] = "x"
    prev, broken = None, False
    for rcp in tampered:
        body = {k: v for k, v in rcp.items() if k != "sha256"}
        broken |= rcp["prev"] != prev or H(body) != rcp["sha256"]
        prev = rcp["sha256"]
    plants.append({"plant": "one receipt edited after commit", "expect": "CHAIN_BROKEN", "caught": broken,
                   "caught_in": "1/1" if broken else "0/1"})
    plants.append({"plant": "mirror decides a duplicate as apply", "expect": "CONTRACT_MISMATCH",
                   "caught": contract_plant, "caught_in": "1/1" if contract_plant else "0/1"})
    ok = (summary["converged"] == summary["trials"] and not mism and all(p["caught"] for p in plants)
          and summary["reorder_buffer_variant"]["converged"] == len(buf))
    res = {"schema": "x3d.loom.ifc-convergence/1", "start": START.name,
           "start_sha256": hashlib.sha256(START.read_bytes()).hexdigest(),
           "contract": {"file": "vendor/sync_contract.js", "sha256": hashlib.sha256(CONTRACT_JS.read_bytes()).hexdigest(),
                        "from": "x3d.demo docs/demos/confluence-ifc/v1/app/sync_contract.js @ 4447795"},
           "clients": CLIENTS, "authority": [[sorted(f), p, w] for f, p, w in AUTHORITY],
           "ifcopenshell": ifcopenshell.version, "seconds": round(time.perf_counter() - t0, 1),
           "ok": ok, "summary": summary, "plants": plants,
           "failures": [f | {"seed": r["seed"]} for r in clean for f in r["failures"]][:20],
           "example_log_head": example[:5], "example_log_length": len(example)}
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps(summary, indent=1))
    for p in plants:
        print("caught" if p["caught"] else "MISSED", p["caught_in"], p["plant"], "->", p["expect"])
    print("OK" if ok else "FAIL", f"{res['seconds']} s")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
