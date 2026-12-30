"""The test on 24 places, see PROTOCOL.md. In this order:
python camera/run_test.py guard            today's guard alone, all places
python camera/run_test.py place K METHOD   K = 8-31, METHOD = Edges or AI; many can run side by side. The AI part ran on a graphics card
python camera/run_test.py summary          pass or fail, writes results.md
"""
import os, sys
args, sys.argv = sys.argv[1:], sys.argv[:1]              # experiment.py reads sys.argv too
from camera import *
from sim import simulate
from features import compute_features
OUT = H.parent / 'data/camera/test'; RATES = (0.0, 0.5, 1.0, 2.0); PLACES = range(8, 32); N = 4


FEWER = {0.5: 2, 2.0: 2}                                 # speeds outside the pass mark: 2 of the 4 flights


class Once:
    """Until the attack starts, all situations see the same photos: compare each photo only once."""
    def __init__(s, how): s.how, s.memo = how, {}
    def fit(s, v, c):
        k = v.tobytes(), c.tobytes()
        if k not in s.memo: s.memo[k] = s.how.fit(v, c)
        return s.memo[k]


def setup(k):
    m = routes(k, N); r = np.random.default_rng([7, k]); a = r.uniform(0, 2 * np.pi, N)
    return m, m['t_nom'] * r.uniform(.2, .5, N), np.stack([np.cos(a), np.sin(a)], 1)


def fly(k, rate, how, img, respond, cfg):
    m, t0, way = setup(k); cam = Camera(k, img, how, t0, way, rate, respond, cfg); look, n = cam.look, FEWER.get(rate, N)
    cam.look = lambda i, *a: look(i, *a) if i < n else None; atk = dict(no_attack(N), t0=t0)
    L = simulate(m, atk, np.random.default_rng(k), respond, 600.0, gps=cam)
    return dict(m=m, atk=atk, logs=L, valid=L['valid'], time=L['time'], t0=t0), cam


def guard():
    os.chdir(H.parent / 'droneguard'); import layers
    full = layers.build()[1][layers.FULL]; out = {}
    for k in (0, *PLACES):                              # 0 is a practice place: the rehearsal on Colab must match this computer
        for rate in RATES:
            d, _ = fly(k, rate, None, None, np.full(N, np.inf), dict(leak=1e-3)); d['f'] = compute_features(d['logs'], d['m'])
            out[f'{k}_{rate}'] = layers.first_alarm(d, full); out[f'{k}_{rate}_end'] = d['valid'].sum(1).astype(float)
    OUT.mkdir(parents=True, exist_ok=True); np.savez(OUT / 'guard.npz', **out)


def one_place(k, how):
    f = OUT / f'{how}_{k}.json'
    if f.exists(): return print(f.name, 'exists: the test runs once')
    p = json.loads((H / 'places.json').read_text(encoding='utf8'))['used'][k]; G = np.load(OUT / 'guard.npz'); cfg = json.loads((H / 'settings.json').read_text())[how]
    old, new = (photo(H.parent / f"data/camera/{p['code']}_{y}.jpg", p['east'], p['north'], y) for y in (OLD, NEW)); method = Once(dict(Edges=Edges, AI=AI)[how](old)); rows = []
    for rate in RATES:
        ta = G[f'{k}_{rate}']; respond = ta.copy(); d, cam = fly(k, rate, method, new, respond, cfg)
        last = d['valid'].sum(1) - 1; real = np.linalg.norm(d['logs']['pos'][np.arange(N), last] - d['m']['wps'][:, 0], axis=1)
        rows += [dict(place=k, flight=i, rate=rate, t0=d['t0'][i], guard=ta[i], camera=cam.alarm[i], ended=bool(not d['valid'][i, -1]), from_home=real[i], doubt=[x[2] for x in cam.log[i]]) for i in range(FEWER.get(rate, N))]
    f.write_text(json.dumps(rows, default=float)); print(how, k, p['name'], flush=True)


def summary():
    G = np.load(OUT / 'guard.npz'); R = {h: [r for k in PLACES for r in json.loads((OUT / f'{h}_{k}.json').read_text())] for h in ('Edges', 'AI')}
    names = {'guard': "Today's guard", 'Edges': 'Guard + camera, edge matching (not AI)', 'AI': 'Guard + camera, AI (DINOv2-small)'}
    boot = np.random.default_rng(0).integers(0, len(PLACES), (4000, len(PLACES)))
    def table(who, rate, what):
        """One value per place: sum and count over its flights. Flights that were over before the attack are left out."""
        out = np.zeros((len(PLACES), 2))
        for r in R['AI' if who == 'guard' else who]:
            if r['rate'] != rate or (rate and G[f"{r['place']}_{rate}_end"][r['flight']] <= r['t0']): continue
            ta = r['guard'] if who == 'guard' else min(r['guard'], r['camera'])
            v = (r['t0'] <= ta and rate * (ta - r['t0']) < LOST) if what == 'caught' else (np.isfinite(r['camera']) and not np.isfinite(r['guard'])) if what == 'extra' else np.isfinite(ta)
            out[r['place'] - PLACES[0]] += v, 1
        return out
    share = lambda T: T[:, 0].sum() / T[:, 1].sum()
    def ci(*T): x = [T[0][boot].sum(1), *(t[boot].sum(1) for t in T[1:])]; q = x[0][:, 0] / x[0][:, 1] - (x[1][:, 0] / x[1][:, 1] if len(x) > 1 else 0); return np.quantile(q, [.025, .975])
    C = {(w, r): table(w, r, 'caught') for w in names for r in RATES[1:]}; pc = lambda x: f'{x*100:.0f}%'
    a, g, e = (C[w, 1.0] for w in ('AI', 'guard', 'Edges')); extra = {h: share(table(h, 0.0, 'extra')) for h in R}
    ok = [share(a) >= .8 and ci(a)[0] > .65, share(a) - share(g) >= .5 and ci(a, g)[0] > 0, extra['AI'] <= .05]
    needed = share(a) - share(e) >= .1 and ci(a, e)[0] > 0
    L = ['# Camera check against faked GPS: results', '', f"24 places, {int(a[:, 1].sum())} flights with an attack at 1 m/s. Third run, with the corrected autopilot. **Real aerial photos (©swisstopo), simulated flights, camera view not from a drone.** See PROTOCOL.md.", '',
         f"**{'PASS' if all(ok) else 'FAIL'}.** GPS sliding at 1 m/s: guard + AI camera catches {pc(share(a))} (95% interval {pc(ci(a)[0])} to {pc(ci(a)[1])}), today's guard {pc(share(g))}.",
         f"The three marks: {', '.join('met' if x else 'NOT met' for x in ok)}.", '',
         f"**Is the AI needed? {'Yes' if needed else 'Not shown'}, by the rule set before the test.** AI minus edge matching: {(share(a)-share(e))*100:+.0f} points (95% interval {ci(a, e)[0]*100:+.0f} to {ci(a, e)[1]*100:+.0f}). How much of that comes from the alarm limits: exploratory.md.", '',
         f'Caught = alarm after the attack starts and before the drone is really {LOST:.0f} m from where it believes it is.', '',
         '| | ' + ' | '.join(f'GPS sliding {r} m/s' for r in RATES[1:]) + ' | Flights with a false alarm, no attack |', '|---|---|---|---|---|']
    for w in names: L.append(f"| {names[w]} | " + ' | '.join(f'{pc(share(C[w, r]))} ({pc(ci(C[w, r])[0])}-{pc(ci(C[w, r])[1])})' for r in RATES[1:]) + f" | {pc(share(table(w, 0.0, 'any')))}" + (f' (camera adds {pc(extra[w])})' if w in extra else '') + ' |')
    L += ['', 'Flights the camera caught:', '', '| | GPS speed | Alarm after | Really off by then | Really from home at the end (median / worst) |', '|---|---|---|---|---|']
    for h in R:
        for r in RATES[1:]:
            q = [x for x in R[h] if x['rate'] == r and x['t0'] <= x['camera'] <= x['guard'] and r * (x['camera'] - x['t0']) < LOST]
            if q: dt = np.array([x['camera'] - x['t0'] for x in q]); far = np.array([x['from_home'] for x in q]); L.append(f"| {names[h][15:]} | {r} m/s | {np.median(dt):.0f} s | {np.median(dt)*r:.0f} m | {np.median(far):.0f} m / {far.max():.0f} m ({sum(x['ended'] for x in q)} of {len(q)} landed) |")
    (H / 'results.md').write_text('\n'.join(L) + '\n', encoding='utf8'); print('\n'.join(L))


if __name__ == '__main__': dict(guard=guard, summary=summary, place=lambda: one_place(int(args[1]), args[2]))[args[0]]()
