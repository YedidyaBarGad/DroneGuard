"""Four-run demo: which protection layer stops which attack? (all data SIMULATED)

Run:  python layers.py [seed]     (after experiment.py [seed], which writes the tuned rule parameters to results*.json)

The guard is closed-loop: fly once to find the first alarm, then re-fly with the same random seed and let
the playbook take over at that moment. All scores use only past data, so both flights match until then.
"""
import json
import numpy as np
import experiment as e
from features import compute_features, debounce
from sim import gen_missions, no_attack, make_attack, simulate, route_geom, project

SP_LIMIT = 1.0      # setpoint may be this far off the approved route (m)
FENCE_MARGIN = 100.0  # geofence: circle around home reaching this far past the farthest waypoint (m)
LINK_CUT = 10.0     # link is lost this long after the attack starts (s)
SEED, SUF = e.SEED, e.SUF
OFF_ROUTE = 5.0     # the drone itself may be this far off the approved route (m); from experiment.py's simplest rule, not tuned
FULL = '+ setpoint check + 5 m limit'      # what the guard uses. The learned monitor catches no more drifts; about 10 s faster, at a threshold that allows about 10% false alarms


def fly(m, atk, seed, respond_at=None, gps=None):
    logs = simulate(m, atk, np.random.default_rng(seed), respond_at, tmax=600.0, gps=gps)
    return dict(m=m, atk=atk, logs=logs, f=compute_features(logs, m), valid=logs['valid'],
                time=logs['time'], t0=atk['t0'])


def score_setpoint(d):
    return np.abs(project(d['logs']['sp'], route_geom(d['m']['wps']))['xt'])


def fence_ratio(d):
    home = d['m']['wps'][:, :1]
    radius = np.linalg.norm(d['m']['wps'] - home, axis=2).max(1) + FENCE_MARGIN
    return np.linalg.norm(d['logs']['mpos'] - home, axis=2) / radius[:, None]


def first_alarm(d, layers):
    """Time of the first alarm from any layer (inf = never)."""
    hit = np.zeros(d['valid'].shape, bool)
    for fn, thr in layers:
        hit |= debounce(fn(d), d['valid'], e.K_DEBOUNCE) > thr
    return np.where(hit.any(1), d['time'][hit.argmax(1)], np.inf)


def build(compare=False):
    """Test missions, protection stacks with their thresholds, and the attacks. compare: also the two stacks that the guard does not use; training takes a while."""
    # Same draws, in the same order, as experiment.py -> same missions, model and thresholds.
    rng = e.rng
    m_tune, m_cal, m_test = gen_missions(150, rng), gen_missions(75, rng), gen_missions(75, rng)
    gen_missions(75, rng, perturb=True)
    tune = e.make_set(m_tune, no_attack(150))
    e.make_set(m_tune, e.drift_atk(m_tune, side=1.0))
    e.make_set(m_tune, make_attack(m_tune, 'burst', rng, side=1.0, mag=15.0, dur=8.0))
    cal = e.make_set(m_cal, no_attack(75))

    fence, setpoint = (fence_ratio, 1.0), (score_setpoint, SP_LIMIT)
    stacks = {
        'Geofence only': [fence],
        '+ setpoint check': [fence, setpoint],
        FULL: [fence, setpoint, (e.score_fixed, OFF_ROUTE)],
    }
    if compare:
        p = json.load(open(f'results{SUF}.json'))['params']
        rules, learned = lambda d: e.score_best(d, p['b'], p['g'], p['w']), e.fit_residual(tune)
        stacks['+ setpoint check + tuned rules'] = [fence, setpoint, (rules, e.calibrate(rules, cal))]
        stacks['+ setpoint check + learned monitor'] = [fence, setpoint, (learned, e.calibrate(learned, cal))]

    drift = make_attack(m_test, 'drift', rng, rate=0.2, side=1.0)
    attacks = {
        'Signed commands shift the route (0.2 m/s)': drift,
        'Hidden drift, commands look correct (0.2 m/s)': dict(drift, hidden=True),
        'Tampered wind compensation, commands look correct': dict(no_attack(75), t0=drift['t0'], rej_after=-1.0),
    }
    return m_test, stacks, attacks


def main():
    m_test, stacks, attacks = build(compare=True)
    sim_seed = SEED + 1000
    normal = fly(m_test, no_attack(75), sim_seed)
    res = {'false_alarm_flights': {k: float(np.isfinite(first_alarm(normal, s)).mean()) for k, s in stacks.items()},
           'attacks': {}}
    after = lambda d: d['valid'] & (d['time'][None] >= d['t0'][:, None])
    peak = lambda d, mask: np.where(mask, np.abs(d['logs']['true_xt']), 0).max(1)
    for a, atk in attacks.items():
        base = fly(m_test, atk, sim_seed)
        base_n = dict(normal, t0=atk['t0'])
        r = res['attacks'][a] = {'no_attack_peak_m': float(np.median(peak(base_n, after(base_n))))}
        for k, s in stacks.items():
            ta = first_alarm(base, s)
            early = ta < atk['t0']                     # false alarm before the attack: guard already went home
            d = fly(m_test, atk, sim_seed, ta)
            T = min(d['valid'].shape[1], base['valid'].shape[1])
            pre = (d['time'][None, :T] < np.minimum(ta, 1e9)[:, None])
            assert np.allclose(d['logs']['pos'][:, :T][pre], base['logs']['pos'][:, :T][pre])  # same flight until alarm
            pk = peak(d, after(d) & (d['logs']['mode'] < 2))[~early]   # flying home is off-route on purpose
            hit = np.isfinite(ta) & ~early
            home = ~d['valid'][:, -1]
            r[k] = dict(early=int(early.sum()), detected=float(hit.sum() / (~early).sum()),
                        delay=float(np.median((ta - atk['t0'])[hit])) if hit.any() else None,
                        peak_med=float(np.median(pk)), peak_p90=float(np.quantile(pk, .9)),
                        before_link_cut=float((hit & (ta < atk['t0'] + LINK_CUT)).sum() / (~early).sum()),
                        home=float(home[hit].mean()) if hit.any() else None)

    L = [f'# Which layer stops which attack? (SIMULATED, seed {SEED}, 75 test flights)', '',
         'Cells: detected / median delay / median peak distance off route (90th percentile). '
         'Flights where a false alarm had already sent the drone home before the attack are left out.', '',
         '| Protection | False-alarm flights | ' + ' | '.join(attacks) + ' |', '|---|---|' + '---|' * len(attacks)]
    for k in stacks:
        c = [res['attacks'][a][k] for a in attacks]
        L.append(f"| {k} | {res['false_alarm_flights'][k]*100:.0f}% | " + ' | '.join(
            f"{x['detected']*100:.0f}% / " + (f"{x['delay']:.0f} s" if x['delay'] is not None else '-')
            + f" / {x['peak_med']:.0f} m ({x['peak_p90']:.0f} m)" for x in c) + ' |')
    L.append('| *No attack, for reference* | | ' + ' | '.join(
        f"{res['attacks'][a]['no_attack_peak_m']:.0f} m" for a in attacks) + ' |')
    L += ['', f'**Link cut {LINK_CUT:.0f} s after the attack starts** (5 m limit). A monitor on the ground can only '
          'alarm before the cut; the onboard one keeps working.', '',
          '| Attack | Ground monitor detects | Onboard monitor detects | Reached home after alarm |', '|---|---|---|---|']
    for a in list(attacks)[1:]:
        x = res['attacks'][a][FULL]
        L.append(f"| {a} | {x['before_link_cut']*100:.0f}% | {x['detected']*100:.0f}% | "
                 + (f"{x['home']*100:.0f}% |" if x['home'] is not None else '- |'))
    open(f'layers{SUF}.md', 'w', encoding='utf8').write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
