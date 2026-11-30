#!/usr/bin/env python3
"""Grade a tools/roundtrip.js run with the render oracle's pre-registered judge (x3d.render-oracle/tools/oracle.py:
object-pixel MAE, AGREE <= 2, NEAR <= 8, FAR > 8; thresholds imported, never set here).
usage: judge.py RUNDIR [--index scenes-260/index.json] -> RUNDIR/judge.json and a table on stdout"""
import sys, json, pathlib, argparse
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / 'x3d.render-oracle' / 'tools'))
import oracle  # metrics(), grade(), load(): the same judge as every pixel number in the Bridge Atlas
ap = argparse.ArgumentParser(); ap.add_argument('run'); ap.add_argument('--all', action='store_true'); a = ap.parse_args()
run = pathlib.Path(a.run); rt = json.loads((run / 'roundtrip.json').read_text())
rows = {}
ENG = 'engine' if (run / 'engine').exists() else 'three'
for name, r in sorted(rt['results'].items()):
    row = {'error': r.get('error'), 'convergence': len(r.get('convergence') or []) if 'convergence' in r else None,
           'walked_losses': (r.get('walked') or {}).get('losses', []), 'walked_types': (r.get('walked') or {}).get('nodeTypes', []), 'echo_types': (r.get('echo') or {}).get('nodeTypes', [])}
    pa = run / 'xite' / 'A' / f'{name}.png'
    for k, ea, eb in (('walked', 'xite', 'xite'), ('echo', 'xite', 'xite'), ('engine', ENG, ENG)):
        pa = run / ea / 'A' / f'{name}.png'; pb = run / eb / ('walked' if k == 'engine' else k) / f'{name}.png'
        if pa.exists() and pb.exists():
            A, B = oracle.load(pa), oracle.load(pb); m = oracle.metrics(A, B)
            blank = not oracle.fg(A).any()
            row[k] = dict(m, grade='BLANK' if blank and not oracle.fg(B).any() else oracle.grade(m))
    rows[name] = row
out = {'rig': {k: rt[k] for k in ('chromium', 'three', 'xite', 'rig')}, 'judge': 'x3d.render-oracle/tools/oracle.py (AGREE <= %s, NEAR <= %s)' % (oracle.AGREE, oracle.NEAR), 'rows': rows}
(run / 'judge.json').write_text(json.dumps(out, indent=1))
from collections import Counter
for k in ('walked', 'echo', 'engine'):
    print(k, dict(Counter((r.get(k) or {}).get('grade', 'ERROR' if r['error'] else 'none') for r in rows.values())))
print('converged', sum(1 for r in rows.values() if r['convergence'] == 0), 'of', len(rows))
for n, r in rows.items():
    w, e, g = r.get('walked') or {}, r.get('echo') or {}, r.get('engine') or {}
    if '--all' in sys.argv or w.get('grade') not in ('AGREE', 'NEAR') or g.get('grade') not in ('AGREE', 'NEAR', 'BLANK'):
        print(f"{n:30s} survive {w.get('grade','-'):5s} {w.get('mae_obj','-'):>7} | engine {g.get('grade','-'):5s} {g.get('mae_obj','-'):>7} | echo {e.get('grade','-'):5s} | conv {r['convergence']} | {'; '.join(r['walked_losses'])[:110]}")
