#!/usr/bin/env python3
"""XSD-validate every file a run wrote (x3d_mcp's vendored x3d-4.0.xsd / x3d-4.1.xsd, chosen by the file's version).
usage: validate.py RUNDIR [walked echo ...] -> RUNDIR/validate.json"""
import sys, json, pathlib
from lxml import etree
HERE = pathlib.Path(__file__).resolve().parent; SCH = HERE.parent.parent / 'x3d.mandala' / 'vendor' / 'x3d_mcp' / 'src' / 'validation' / 'schemas'
xsd = {v: etree.XMLSchema(etree.parse(str(SCH / f'x3d-{v}.xsd'))) for v in ('4.0', '4.1')}
run = pathlib.Path(sys.argv[1]); kinds = sys.argv[2:] or ['walked', 'echo']; out = {}
for k in kinds:
    res = {}
    for f in sorted((run / k).glob('*.x3d')):
        try:
            doc = etree.parse(str(f)); v = doc.getroot().get('version', '4.0'); s = xsd.get(v, xsd['4.0'])
            res[f.stem] = [] if s.validate(doc) else [str(e)[:200] for e in s.error_log][:3]
        except Exception as e: res[f.stem] = ['parse: ' + str(e)[:200]]
    bad = {n: e for n, e in res.items() if e}
    out[k] = {'files': len(res), 'valid': len(res) - len(bad), 'invalid': bad}
    print(k, len(res) - len(bad), 'of', len(res), 'valid')
(run / 'validate.json').write_text(json.dumps(out, indent=1))
