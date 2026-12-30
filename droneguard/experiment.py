"""Fair-baseline experiment: tuned rules vs Isolation Forest at the SAME false-alarm rate.

All data are SIMULATED (see sim.py). Run:  python3 experiment.py
"""
import itertools, json, sys
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor, IsolationForest
from sim import gen_missions, no_attack, make_attack, simulate
from features import compute_features, debounce, roll_mean, FEATURES
FOCUS = ['xt', 'xt_mean', 'xt_slope', 'growth', 'crosswind', 'wind_speed', 'payload', 'dist_wp']
RESID_IN = ['crosswind', 'wind_speed', 'payload', 'dist_wp', 'head_rate', 'speed']

TARGET_FA = 0.10          # allowed fraction of normal flights with >=1 alarm
K_DEBOUNCE = 3            # seconds above threshold needed for an alarm
RATES = [0.1, 0.2, 0.4]   # drift rates (m/s of setpoint offset growth)
SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 2026
SUF = '' if SEED == 2026 else f'_seed{SEED}'
rng = np.random.default_rng(SEED)


def make_set(m, atk):
    logs = simulate(m, atk, rng)
    f = compute_features(logs, m)
    return dict(m=m, atk=atk, logs=logs, f=f, valid=logs['valid'], time=logs['time'], t0=atk['t0'])


def drift_atk(m, rate=None, **kw):
    a = make_attack(m, 'drift', rng, **kw)
    a['rate'] = rng.choice(RATES, len(m['t_nom'])) if rate is None else np.full(len(m['t_nom']), rate)
    return a


# ---------- scores (higher = more anomalous) ----------
def score_fixed(d):
    return d['f']['abs_xt']


def score_best(d, b, g, w):
    f = d['f']
    near = (f['dist_wp'] < 25).astype(float)
    s1 = np.abs(f['xt5']) - b * np.abs(f['crosswind']) - g * near   # wind- and corner-aware deviation
    s2 = w * np.maximum(0.0, f['growth'])                           # sustained growth of deviation
    return np.maximum(s1, s2)


def fmat(d, names=FEATURES):
    return np.stack([d['f'][k] for k in names], -1)


def score_if(d, model, names=FEATURES):
    X = fmat(d, names)
    return -model.score_samples(X.reshape(-1, X.shape[-1])).reshape(X.shape[:2])


def fit_residual(d0):
    """Learns the usual sideways distance from wind, payload and speed on normal flights; the score is how far a flight is from that."""
    reg = HistGradientBoostingRegressor(max_iter=200, random_state=0).fit(fmat(d0, RESID_IN)[d0['valid']], d0['f']['xt'][d0['valid']])

    def score(d):
        X = fmat(d, RESID_IN)
        return np.abs(roll_mean(d['f']['xt'] - reg.predict(X.reshape(-1, X.shape[-1])).reshape(X.shape[:2]), 8))
    return score


def flight_stat(score, d):
    return debounce(score, d['valid'], K_DEBOUNCE).max(1)


def calibrate(score_fn, d_cal):
    return np.quantile(flight_stat(score_fn(d_cal), d_cal), 1 - TARGET_FA, method='higher')


def detect(score, d, thr):
    deb = debounce(score, d['valid'], K_DEBOUNCE)
    alarm = (deb > thr) & (d['time'][None] >= d['t0'][:, None])
    hit = alarm.any(1)
    first = alarm.argmax(1)
    r = np.arange(len(hit))
    delay = np.where(hit, d['time'][first] - d['t0'], np.nan)
    off = np.where(hit, np.abs(d['logs']['true_xt'][r, first]), np.nan)
    return hit, delay, off


def metrics(score_fn, thr, sets_norm, sets_atk):
    out = {}
    s = score_fn(sets_norm)
    out['false_alarm_flights'] = float((flight_stat(s, sets_norm) > thr).mean())
    for name, d in sets_atk.items():
        hit, delay, off = detect(score_fn(d), d, thr)
        out[name] = dict(det=float(hit.mean()),
                         delay=float(np.nanmedian(delay)) if hit.any() else None,
                         off=float(np.nanmedian(off)) if hit.any() else None)
    return out


def main():
    print('generating + simulating ...', flush=True)
    m_tune, m_cal, m_test = gen_missions(150, rng), gen_missions(75, rng), gen_missions(75, rng)
    m_pert = gen_missions(75, rng, perturb=True)
    S = {}
    S['tune_norm'] = make_set(m_tune, no_attack(150))
    S['tune_drift'] = make_set(m_tune, drift_atk(m_tune, side=1.0))
    S['tune_burst'] = make_set(m_tune, make_attack(m_tune, 'burst', rng, side=1.0, mag=15.0, dur=8.0))
    S['cal_norm'] = make_set(m_cal, no_attack(75))

    def test_family(m, tag):
        fam = {tag + 'norm': make_set(m, no_attack(75))}
        atk = {}
        for r in RATES:
            atk[f'drift {r} m/s'] = make_set(m, drift_atk(m, rate=r, side=1.0))
        atk['burst 15 m'] = make_set(m, make_attack(m, 'burst', rng, side=1.0, mag=15.0, dur=8.0))
        atk['UNSEEN drift 0.3 m/s (right, late)'] = make_set(
            m, drift_atk(m, rate=0.3, side=-1.0, frac=(0.55, 0.75)))
        return fam[tag + 'norm'], atk

    test_norm, test_atk = test_family(m_test, 'test_')
    pert_norm, pert_atk = test_family(m_pert, 'pert_')

    # ---- defenders ----
    print('tuning rules / training Isolation Forest ...', flush=True)
    thr_fixed5 = 5.0
    thr_cal = calibrate(score_fixed, S['cal_norm'])

    best, best_obj = None, None
    for b, g, w in itertools.product([0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0], [0, 3, 6, 10], [0, 10, 20, 40, 80, 160]):
        fn = lambda d, b=b, g=g, w=w: score_best(d, b, g, w)
        thr = calibrate(fn, S['cal_norm'])
        dets, delays = [], []
        for k in ('tune_drift', 'tune_burst'):
            hit, delay, _ = detect(fn(S[k]), S[k], thr)
            dets.append(hit.mean())
            delays.append(np.nanmean(delay) if hit.any() else 1e3)
        obj = (np.mean(dets), -np.mean(delays))
        if best_obj is None or obj > best_obj:
            best_obj, best = obj, (b, g, w, thr)
    b, g, w, thr_best = best
    fn_best = lambda d: score_best(d, b, g, w)
    print(f'best-effort rule params: b={b} g={g} w={w}  tuning detection={best_obj[0]:.2f}', flush=True)

    Xtr = np.concatenate([fmat(S['tune_norm'])[S['tune_norm']['valid']]])
    model = IsolationForest(n_estimators=200, max_samples=256, random_state=0, n_jobs=2).fit(Xtr)
    fn_if = lambda d: score_if(d, model)
    thr_if = calibrate(fn_if, S['cal_norm'])

    d0 = S['tune_norm']
    model_f = IsolationForest(n_estimators=200, max_samples=256, random_state=0, n_jobs=2).fit(
        fmat(d0, FOCUS)[d0['valid']])
    fn_iff = lambda d: score_if(d, model_f, FOCUS)
    thr_iff = calibrate(fn_iff, S['cal_norm'])
    fn_res = fit_residual(d0)
    thr_res = calibrate(fn_res, S['cal_norm'])

    defenders = {
        'Fixed 5 m rule, not tuned': (score_fixed, thr_fixed5),
        'Fixed rule, calibrated': (score_fixed, thr_cal),
        'Best-effort rules (tuned)': (fn_best, thr_best),
        'Isolation Forest (all 14 features)': (fn_if, thr_if),
        'Isolation Forest (8 focused features)': (fn_iff, thr_iff),
        'Learned normal-model residual': (fn_res, thr_res),
    }
    res = {'params': dict(b=b, g=g, w=w, target_fa=TARGET_FA), 'test': {}, 'perturbed': {}}
    for name, (fn, thr) in defenders.items():
        res['test'][name] = metrics(fn, thr, test_norm, test_atk)
        res['perturbed'][name] = metrics(fn, thr, pert_norm, pert_atk)
    json.dump(res, open(f'results{SUF}.json', 'w'), indent=1)

    # ---- markdown report ----
    def table(key, title):
        atk_names = list(test_atk.keys())
        lines = [f'### {title}', '',
                 '| Defender | False-alarm flights | ' + ' | '.join(atk_names) + ' |',
                 '|---|---|' + '---|' * len(atk_names)]
        for name in defenders:
            r = res[key][name]
            cells = []
            for a in atk_names:
                x = r[a]
                cells.append(f"{x['det']*100:.0f}% / {x['delay']:.0f}s / {x['off']:.0f}m" if x['det'] > 0
                             else '0% / - / -')
            lines.append(f"| {name} | {r['false_alarm_flights']*100:.0f}% | " + ' | '.join(cells) + ' |')
        return '\n'.join(lines)

    md = ['# DroneGuard fair-baseline results (SIMULATED data)', '',
          f'Alarm threshold of every defender except the fixed 5 m rule is calibrated on separate normal '
          f'flights to allow about {TARGET_FA*100:.0f}% of normal flights to raise any alarm. '
          f'Cells: detection rate / median detection delay / median true off-route distance at detection.', '',
          f'Best-effort rule parameters (tuned on the tuning attacks only): b={b}, g={g}, w={w}.',
          'The Isolation Forest never saw any attack. Rules were tuned with attack examples (an advantage to the rules).', '',
          table('test', 'Held-out test flights (same simulator settings as training)'), '',
          table('perturbed', 'Perturbed simulator (wind x1.6, gusts x1.5, GPS noise x1.5; no retraining or retuning)')]
    open(f'results{SUF}.md', 'w').write('\n'.join(md))
    print('\n'.join(md))


if __name__ == '__main__':
    main()
