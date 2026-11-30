#!/usr/bin/env python3
"""Grade tools/behaviour_judge.js recordings: does Babylon playing the glTF + KHR_interactivity move each target the way X_ITE
moves it playing the X3D?  usage: behaviour_judge.py OUTDIR [recordings.json ...] -> OUTDIR/behaviour-judge.json + table

PRE-REGISTERED (written before the first graded run; do not tune after):
  per channel (target node, field), on Babylon's samples, against X_ITE's trajectory interpolated at the same time:
    translation, scale  error = |vB - vA| / R, R = extent of X_ITE's motion (diagonal of its bounding box), floor 1e-3
    rotation            error = angle between the two rotations, in degrees
  time: a click clock is timed from each engine's own click; a load clock from the start of recording, and because an X3D
        looping TimeSensor with startTime 0 runs on the epoch while a glTF onStart animation starts at load, the phase is
        fitted over one period and reported (a documented difference, cases/khr-interactivity-map.json TimeSensor).
        Click clocks may shift by up to 0.35 s (input latency), fitted and reported.
  statistic: 95th percentile over Babylon's samples inside the window both engines cover
  AGREE  <= 2 % of R (2 degrees)    NEAR <= 8 % (8 degrees)    FAR above
  settle: on load clocks the first 0.5 s of Babylon's recording are left out (its first frames after load compile shaders while
          X_ITE's clock is already running); the strict figure with them is reported beside the grade as p95_strict
  plus HOLD: before the click, Babylon's value must equal X_ITE's first value (a clock that starts by itself is caught).

CORRECTION (29 Nov 2026, after graded runs; thresholds and statistic unchanged, LOOM-v1 FM 619):
  "the phase is fitted over one period" was implemented as a linear time shift, which cannot align a loop's wrap that falls
  inside one engine's recording window and outside the other's. Because X3D's epoch phase is random per run, the same scene
  graded AGREE in one run and FAR in the next (the same 66 channels: 41 AGREE / 21 FAR, then 29 AGREE / 31 FAR, files unchanged).
  Loop clocks are now compared on phase, t mod period, with no interpolation across a phase X_ITE never sampled, and
  tools/behaviour_judge.js records at least one period + 1.5 s of a loop (cap 22 s). The planted controls were re-graded
  with the corrected comparison and are all still caught (receipts/behaviour/).

POINTER TIER, PRE-REGISTERED (written 29 Nov 2026 before its first graded run; do not tune after):
  colour / opacity (material channels: baseColorFactor = X3D base colour + 1 - transparency, emissiveFactor = emissiveColor),
    read as engine state (X_ITE: the Material node's fields; Babylon: the mesh material's albedo/emissive colour and alpha).
    For a Shape whose geometry has a Color node (channel ~vc) the X_ITE base colour is read as white: the node replaces it (added 30 Nov 2026)
    error = largest absolute component difference (colour units on [0, 1]); same p95, AGREE <= 0.02, NEAR <= 0.08
  visibility (KHR_node_visibility from Switch.whichChoice or X3DBoundedObject.visible; X_ITE: whichChoice == i / visible;
    Babylon: the glTF node's isVisible): error = the share of Babylon's samples whose visibility differs from X_ITE's at the
    same (fitted) time; AGREE <= 0.02, NEAR <= 0.08
  time alignment, settle window, loop folding and HOLD exactly as above."""
import sys, json, math, pathlib, bisect
AG, NE = 0.02, 0.08
AGD, NED = 2.0, 8.0

def q_aa(a):
    x, y, z, t = a; n = math.sqrt(x * x + y * y + z * z) or 1.0; s = math.sin(t / 2)
    return (x / n * s, y / n * s, z / n * s, math.cos(t / 2))
def q_ang(p, q):
    d = abs(sum(a * b for a, b in zip(p, q))); return math.degrees(2 * math.acos(min(1.0, d)))
def lerp(a, b, u): return [x + (y - x) * u for x, y in zip(a, b)]
def nlerp(a, b, u):
    if sum(x * y for x, y in zip(a, b)) < 0: b = [-x for x in b]
    v = lerp(a, b, u); n = math.sqrt(sum(x * x for x in v)) or 1; return [x / n for x in v]
def series(samples, tgt, field, engine, t0):
    out = []
    for s in samples:
        v = s.get(tgt)
        if not v: continue
        if field == 'rotation': val = v['quat'] if 'quat' in v else list(q_aa(v['rotation']))
        elif 'value' in v: val = v['value']
        else: val = v[field]
        out.append((s['t'] / 1000.0 - t0, val))
    return out
def at(ser, t, rot):
    ts = [x[0] for x in ser]; i = bisect.bisect_left(ts, t)
    if i <= 0 or i >= len(ser): return None
    (ta, va), (tb, vb) = ser[i - 1], ser[i]; u = (t - ta) / ((tb - ta) or 1)
    return nlerp(va, vb, u) if rot else lerp(va, vb, u)
def err(a, b, rot, R, kind=None):
    if kind == 'mat': return max(abs(x - y) for x, y in zip(a, b))
    if kind == 'vis': return float(round(a[0]) != round(b[0]))
    return q_ang(a, b) if rot else math.dist(a, b) / R
def pid(ch): return ch['target'] + '.' + ch['field'] + ('#%d' % ch['eq'] if ch.get('eq') is not None else '') + ('~vc' if ch.get('vertexColours') else '')
def grade(e, rot): return ('AGREE' if e <= (AGD if rot else AG) else 'NEAR' if e <= (NED if rot else NE) else 'FAR')

def judge_channel(rec, clock, ch):
    kind = ch.get('kind') if ch.get('kind') in ('mat', 'vis') else None
    tgt, field = (('ptr:' + pid(ch)), 'value') if kind else (ch['def'], ch['field']); rot = field == 'rotation'
    sel = clock['trigger'].startswith('select:')
    if sel:
        k = rec['select'].index(clock['trigger'][7:]) if clock['trigger'][7:] in rec['select'] else 0
        ca, cb = rec['xite']['clicks'], rec['babylon']['clicks']
        if len(ca) <= k or len(cb) <= k: return {'grade': 'NO-CLICK'}
        ta0, tb0 = ca[k] / 1000.0, cb[k] / 1000.0
    else: ta0 = tb0 = 0.0
    A, B = series(rec['xite']['samples'], tgt, field, 'xite', ta0), series(rec['babylon']['samples'], tgt, field, 'babylon', tb0)
    if len(A) < 3 or len(B) < 3: return {'grade': 'NO-DATA', 'a': len(A), 'b': len(B)}
    if rot or kind: R = 1.0
    else:
        lo = [min(v[i] for _, v in A) for i in range(3)]; hi = [max(v[i] for _, v in A) for i in range(3)]; R = max(math.dist(lo, hi), 1e-3)
    period = clock['cycleInterval'] * max(ch['key'][-1], 1e-6) if clock['loop'] else None
    if clock['loop'] and not sel: shifts = [i * 0.01 for i in range(int(period / 0.01) + 1)]
    else: shifts = [i * 0.005 - 0.35 for i in range(141)]
    import numpy as np
    TA = np.array([t for t, _ in A]); VA = np.array([v for _, v in A], dtype=float)
    TB = np.array([t for t, _ in B]); VB = np.array([v for _, v in B], dtype=float)
    if len(TB) > 600: keep = np.linspace(0, len(TB) - 1, 600).astype(int); TB, VB = TB[keep], VB[keep]   # thinning only: the statistic is a percentile
    if rot:   # one hemisphere along X_ITE's track, so componentwise interpolation + normalise is the nlerp of neighbouring samples
        for i in range(1, len(VA)):
            if VA[i] @ VA[i - 1] < 0: VA[i] = -VA[i]
    fold = bool(clock['loop'] and not sel)
    if fold:   # loop clocks: X_ITE runs in epoch phase, so compare on phase (t mod period), never on linear time. A linear
        # shift cannot align a wrap that falls inside one recording window and outside the other (LOOM-v1 FM 619).
        o = np.argsort(TA % period); PA, VAf = (TA % period)[o], VA[o]
        dt = np.median(np.diff(TA)) if len(TA) > 1 else 0.05
        if rot:
            for i in range(1, len(VAf)):
                if VAf[i] @ VAf[i - 1] < 0: VAf[i] = -VAf[i]
    def score(d, settle=0.0 if sel else 0.5):
        m = (TB >= settle) & (TB >= 0.05) if sel else (TB >= settle)
        if fold:
            t = (TB[m] + d) % period; i = np.searchsorted(PA, t)
            ok = (i > 0) & (i < len(PA)); ii = np.clip(i, 1, len(PA) - 1)
            ok &= (PA[ii] - PA[ii - 1]) <= 3 * dt   # no interpolation across a phase gap X_ITE never sampled
            t = t[ok]; vb = VB[m][ok]
            if len(t) < max(5, len(TB) // 4): return None
            va = np.stack([np.interp(t, PA, VAf[:, k]) for k in range(VA.shape[1])], 1)
        else:
            t = TB[m] + d; ok = (t > TA[0]) & (t < TA[-1]); t = t[ok]; vb = VB[m][ok]
            if len(t) < max(5, len(TB) // 4): return None
            va = np.stack([np.interp(t, TA, VA[:, k]) for k in range(VA.shape[1])], 1)
        if kind == 'vis': e = (np.round(va[:, 0]) != np.round(vb[:, 0])).astype(float); return (float(e.mean()), float(d), int(len(e)))
        if kind == 'mat': e = np.abs(va - vb).max(1)
        elif rot: va /= np.linalg.norm(va, axis=1, keepdims=True); e = np.degrees(2 * np.arccos(np.clip(np.abs((va * vb).sum(1)), 0, 1)))
        else: e = np.linalg.norm(va - vb, axis=1) / R
        return (float(np.percentile(e, 95, method='lower')), float(d), int(len(e)))
    best = None
    for d in shifts:
        s_ = score(d)
        if s_ and (best is None or s_[0] < best[0]): best = s_
    if best:   # refine the shift to 1 ms around the coarse best (search resolution, not a threshold)
        for k in range(-10, 11):
            s_ = score(best[1] + k * 0.001)
            if s_ and s_[0] < best[0]: best = s_
    out = {'R': round(R, 4)}
    if best is None: return dict(out, grade='NO-OVERLAP')
    strict = score(best[1], 0.0)
    out.update(p95_strict=round(strict[0], 4) if strict else None, p95=round(best[0], 4), shift_s=round(best[1], 3), samples=best[2], grade=grade(best[0], rot), unit='deg' if rot else 'colour units' if kind == 'mat' else 'share of samples' if kind == 'vis' else 'fraction of R')
    if sel:   # HOLD: before the click Babylon must sit where X_ITE starts
        pre = [v for t, v in B if t < -0.05][::max(1, len(B) // 600)]; a0 = A[0][1]
        if pre:
            h = max(err(a0, v, rot, R, kind) for v in pre); out['hold'] = round(h, 4)
            if h > (NED if rot else NE): out['grade'] = 'FAR'; out['why'] = 'moved before the click'
    return out

def observable(ch, control, rinfo=None):
    """can this planted fault change what the channel does at all? a still channel cannot be caught by anything; a palindromic
    one (keys out and back) is unchanged by reversing its outputs; retargeting needs another target that moves differently"""
    kv, rot = ch['keyValue'], ch['field'] == 'rotation'
    if control == 'retarget' and ch.get('kind') in ('mat', 'vis') and not (rinfo or {}).get('materials' if ch['kind'] == 'mat' else 'nodes'): return False   # the file had nothing else to point at
    same = (lambda a, b: q_ang(q_aa(a), q_aa(b)) < 1e-3) if rot else (lambda a, b: math.dist(a, b) < 1e-6)
    still = all(same(kv[0], v) for v in kv)
    if still: return False
    if control == 'reverse': return not all(same(kv[i], kv[-1 - i]) for i in range(len(kv)))
    return True

out_dir = pathlib.Path(sys.argv[1]); files = sys.argv[2:] or ['recordings.json']
result = {'judge': __doc__.split('PRE-REGISTERED')[1].strip(), 'runs': {}}
main_grades = {}   # filled from the first file graded (recordings.json, the main run): controls skip channels that are FAR there
for f in files:
    rec = json.loads((out_dir / f).read_text()); beh = json.loads((out_dir / 'behaviour.json').read_text())['scenes']; rows = {}
    for name, r in rec['scenes'].items():
        if r.get('error') or 'xite' not in r: rows[name] = {'error': r.get('error')}; continue
        chans = {}
        for clock in beh[name]['clocks']:
            for ch in clock['chans']:
                j = judge_channel(r, clock, ch)
                if rec.get('control') and rec['control'] != 'floor':
                    j['observable'] = observable(ch, rec['control'], r.get('retargeted')); j['caught'] = j.get('grade') in ('FAR', 'NEAR')
                    mg = main_grades.get((name, f"{clock['ts']}:{pid(ch) if ch.get('kind') in ('mat', 'vis') else ch['def'] + '.' + ch['field']}"))
                    if mg == 'FAR': j['observable'] = False; j['why_not_counted'] = 'already FAR in the main run: a control cannot be caught on a channel that fails without it'
                chans[f"{clock['ts']}:{pid(ch) if ch.get('kind') in ('mat', 'vis') else ch['def'] + '.' + ch['field']}"] = j
        rows[name] = chans
    if not rec.get('control') and not rec.get('compat') and not main_grades:
        main_grades = {(n, k): v.get('grade') for n, s_ in rows.items() for k, v in s_.items() if isinstance(v, dict)}
    result['runs'][f] = {'control': rec.get('control'), 'rig': {k: rec.get(k) for k in ('chromium', 'xite', 'babylon')}, 'scenes': rows}
    from collections import Counter
    c = Counter(v['grade'] for s in rows.values() for v in s.values() if isinstance(v, dict) and 'grade' in v)
    print(f, rec.get('control') or 'main', dict(c))
    if rec.get('control') and rec['control'] != 'floor':
        obs = [v for s_ in rows.values() for v in s_.values() if isinstance(v, dict) and v.get('observable')]
        result['runs'][f]['caught'] = f"{sum(v['caught'] for v in obs)} of {len(obs)} observable channels"; print('   caught', result['runs'][f]['caught'])
    for n, s in rows.items():
        for k, v in s.items():
            if isinstance(v, dict) and 'grade' in v: print(f"  {n:16s} {k:34s} {v['grade']:6s} p95 {v.get('p95')} {v.get('unit','')} shift {v.get('shift_s')} hold {v.get('hold','-')} {v.get('why','')}")
(out_dir / 'behaviour-judge.json').write_text(json.dumps(result, indent=1))
