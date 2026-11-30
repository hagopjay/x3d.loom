#!/usr/bin/env python3
"""Per-node change of an x3d.export run against the committed receipts (the CI gate).
usage: delta.py NEW_RUNDIR BASELINE_score.json [--markdown OUT.md]   exit 1 on a regression
A regression: a node whose status gets worse (same/equiv > engine > lost), a scene that converged and no longer does,
or a written file that stops validating. Improvements are listed so the receipts can be refreshed in the same PR."""
import sys, json, pathlib
RANK = {'written': 3, 'equivalent': 3, 'engine-only': 2, 'carried': 1, 'lost': 0, 'not-held': None, 'not-run': None, 'error': -1}
run, base = pathlib.Path(sys.argv[1]), json.loads(pathlib.Path(sys.argv[2]).read_text())
new = json.loads((run / 'score.json').read_text()); val = json.loads((run / 'validate.json').read_text()) if (run / 'validate.json').exists() else {}
worse, better = [], []
for n, b in base['nodes'].items():
    a = new['nodes'].get(n); rb, ra = RANK.get(b['walked']), RANK.get((a or {}).get('walked', 'error'))
    if rb is None and ra is None: continue
    if ra is not None and rb is not None and ra < rb: worse.append((n, b['walked'], a['walked'] if a else 'missing'))
    elif ra is not None and rb is not None and ra > rb: better.append((n, b['walked'], a['walked']))
    if b.get('converged') and a and a.get('converged') is False: worse.append((n, 'converged', 'not converged'))
bad_xsd = (val.get('walked') or {}).get('invalid', {})
for n in bad_xsd: worse.append((n, 'XSD valid', 'invalid'))
lines = [f"## x3d.export round trip ({new['engine']})", '', f"visible back from engine state: {new['walked_from_engine_state']} (baseline {base['walked_from_engine_state']}); converged {new['converged']} of {new['scenes']} (baseline {base['converged']})", '']
if worse: lines += ['**Regressions**', ''] + [f'- {n}: {x} → {y}' for n, x, y in worse] + ['']
if better: lines += ['**Improvements** (refresh `x3d.export/receipts/` in this PR)', ''] + [f'- {n}: {x} → {y}' for n, x, y in better] + ['']
if not worse and not better: lines.append('No node changed status.')
md = '\n'.join(lines); print(md)
if '--markdown' in sys.argv: pathlib.Path(sys.argv[sys.argv.index('--markdown') + 1]).write_text(md + '\n')
sys.exit(1 if worse else 0)
