#!/usr/bin/env python3
"""Per-node score of an engine -> X3D run, against the 260 nodes of X3DUOM 4.0 (x3d.render-oracle/scenes-260/index.json).
usage: score.py RUNDIR [--engine three|babylon] -> RUNDIR/score.json + a summary

For the scene named after node N (one node under test):
  walked  written      N is in the file written from engine state (tags stripped), and its picture survives (AGREE/NEAR vs X_ITE) or it draws nothing
          equivalent   N is not in the file but its picture survives: the engine kept the effect, not the node (IndexedFaceSet -> IndexedTriangleSet)
          engine-only  the picture does not survive in X_ITE, but the engine draws the written file as it drew the source (AGREE/NEAR):
                       the exporter is faithful and the engine itself differs from X_ITE for this node
          lost         neither: what the engine drew is not in the file (shader code, renderer closures, multi-pass layers)
          not-held     an invisible node (event, sound, metadata...) that is not in the file: the engine scene does not hold it
  echo    written      N is in the file written from the reader's own X3D world (carry-through, an upper bound, not engine state)
Deferred scenes (16) were not run: 'not-run'."""
import sys, json, pathlib, argparse
from collections import Counter
HERE = pathlib.Path(__file__).resolve().parent
ap = argparse.ArgumentParser(); ap.add_argument('run'); ap.add_argument('--engine', default='three'); a = ap.parse_args()
run = pathlib.Path(a.run); J = json.loads((run / 'judge.json').read_text())['rows']; RT = json.loads((run / 'roundtrip.json').read_text())
IDX = json.loads((HERE.parent.parent / 'x3d.render-oracle' / 'scenes-260' / 'index.json').read_text())
ok = lambda g: g in ('AGREE', 'NEAR', 'BLANK')
nodes = {}
for n, info in IDX.items():
    r = J.get(n)
    if r is None or r.get('error'): nodes[n] = {'walked': 'not-run' if r is None else 'error', 'echo': 'not-run' if r is None else 'error', 'kind': info['kind']}; continue
    w, g, e = (r.get('walked') or {}).get('grade'), (r.get('engine') or {}).get('grade'), (r.get('echo') or {}).get('grade')
    inW, inE = n in r['walked_types'], n in r['echo_types']
    if info['kind'] == 'invisible': ws = 'written' if inW else 'not-held'
    elif ok(w): ws = 'written' if inW else 'equivalent'
    elif ok(g): ws = 'engine-only'
    else: ws = 'lost'
    nodes[n] = {'walked': ws, 'echo': 'written' if inE and (info['kind'] == 'invisible' or ok(e) or e == 'FAR') else 'dropped', 'kind': info['kind'],
                'survive': w, 'engine_grade': g, 'echo_grade': e, 'converged': r['convergence'] == 0, 'losses': r['walked_losses']}
cw, ce = Counter(v['walked'] for v in nodes.values()), Counter(v['echo'] for v in nodes.values())
lit = {k: v for k, v in J.items() if k.startswith('lit_')}
out = {'engine': a.engine, 'rig': {k: RT.get(k) for k in ('chromium', 'three', 'babylon', 'xite', 'rig')}, 'walked': dict(cw), 'echo': dict(ce),
       'walked_from_engine_state': cw['written'] + cw['equivalent'], 'faithful_to_engine': cw['written'] + cw['equivalent'] + cw['engine-only'],
       'converged': sum(1 for v in J.values() if v['convergence'] == 0), 'scenes': len(J),
       'lit': {k: {'survive': (v.get('walked') or {}).get('grade'), 'mae': (v.get('walked') or {}).get('mae_obj'), 'engine': (v.get('engine') or {}).get('grade')} for k, v in lit.items()}, 'nodes': nodes}
(run / 'score.json').write_text(json.dumps(out, indent=1))
print(json.dumps({k: out[k] for k in ('engine', 'walked', 'echo', 'walked_from_engine_state', 'faithful_to_engine', 'converged', 'scenes')}))
for k, v in lit.items(): print(k, out['lit'][k])
