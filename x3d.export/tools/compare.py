#!/usr/bin/env python3
"""Three engines, one corpus, one judge: per-node table of score.json files (three.js, Babylon, Blender).
usage: compare.py OUT.json three=RUN babylon=RUN blender=RUN  -> OUT.json + receipts-style summary on stdout
'visible' counts only nodes whose scene draws something; 'carried' counts invisible nodes an engine wrote back (Blender's carry
and behaviour graph keep authored XML: a tag, not engine data, so it is reported apart, as the atlas does)."""
import sys, json, pathlib
from collections import Counter
out = pathlib.Path(sys.argv[1]); runs = dict(a.split('=', 1) for a in sys.argv[2:] if not a.startswith('board='))
board = next((json.loads(pathlib.Path(a[6:]).read_text())['nodes'] for a in sys.argv[2:] if a.startswith('board=')), {})   # x3d-blender-io tools/node_board_measured.json: which nodes the add-on only carries
S = {k: json.loads((pathlib.Path(v) / 'score.json').read_text()) for k, v in runs.items()}
if 'blender' in S and board:   # a node the add-on only carries comes back as written XML, not as Blender data: a tag, reported apart
    for x, v in S['blender']['nodes'].items():
        if v['walked'] in ('written', 'equivalent') and (board.get(x) or {}).get('read') == 'carries': v['walked'] = 'carried'
names = sorted(next(iter(S.values()))['nodes'])
summary = {}
for k, s in S.items():
    n = s['nodes']; vis = {x: v for x, v in n.items() if v['kind'] == 'visible'}; inv = {x: v for x, v in n.items() if v['kind'] == 'invisible'}
    summary[k] = {'visible_nodes': len(vis), 'visible_survive': sum(v['walked'] in ('written', 'equivalent') for v in vis.values()),
                  'visible_same_type': sum(v['walked'] == 'written' for v in vis.values()), 'visible_engine_only': sum(v['walked'] == 'engine-only' for v in vis.values()),
                  'visible_lost': sum(v['walked'] == 'lost' for v in vis.values()), 'visible_carried': sum(v['walked'] == 'carried' for v in vis.values()), 'invisible_written': sum(v['walked'] in ('written', 'carried') for v in inv.values()), 'invisible_carried': sum(v['walked'] == 'carried' for v in inv.values()),
                  'echo_written': s['echo'].get('written', 0), 'converged': s['converged'], 'scenes': s['scenes'],
                  'lit_agree': sum(1 for v in s['lit'].values() if v['survive'] in ('AGREE', 'NEAR')), 'lit': len(s['lit']), 'rig': s['rig']}
rows = {x: {k: S[k]['nodes'][x]['walked'] for k in S} for x in names}
both = [x for x, r in rows.items() if all(v in ('written', 'equivalent') for v in r.values())]
none = [x for x, r in rows.items() if S[next(iter(S))]['nodes'][x]['kind'] == 'visible' and not any(v in ('written', 'equivalent', 'engine-only') for v in r.values())]
res = {'summary': summary, 'all_engines_survive': both, 'no_engine_survives': none, 'nodes': rows}
out.write_text(json.dumps(res, indent=1))
for k, v in summary.items(): print(k, {a: b for a, b in v.items() if a != 'rig'})
print('visible nodes every engine brings back:', len(both)); print('visible nodes no engine brings back:', len(none), none)
