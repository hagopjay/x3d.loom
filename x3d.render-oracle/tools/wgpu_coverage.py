#!/usr/bin/env python3
"""Puts the one-node files of `x3d-view coverage` together. usage: wgpu_coverage.py DIR > wgpu-coverage.json
static: what the loader says it does with the node. observed: what loading and drawing its scene did. null: no answer in the time it had."""
import sys, json, pathlib
idx = json.load(open(pathlib.Path(__file__).parent.parent / 'scenes-260' / 'index.json')); D = pathlib.Path(sys.argv[1]); gpu = None; L = []
for n in sorted(idx):
    f = D / f'{n}.json'; r = {'static': None, 'observed': None}
    if f.exists():
        d = json.load(open(f)); gpu = d['gpu']; x = d['nodes'][0]; p = x['report']; r = {'static': x['static'], 'observed': x['observed']}
        r |= {k: p[k] for k in ('unsupported', 'ignored', 'approximated') if p[k]}
    L.append(f'  {json.dumps(n)}: {json.dumps(r)}')
print('{\n "gpu": ' + json.dumps(gpu) + ',\n "nodes": {\n' + ',\n'.join(L) + '\n }\n}')
