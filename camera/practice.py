"""Practice places only: record how each photo fits the map (record), then choose the settings (tune). See PROTOCOL.md.
Run: python camera/practice.py record PLACE METHOD   (0-7, Edges or AI), then: python camera/practice.py tune"""
import itertools, sys
from camera import *
from sim import simulate
OUT = H.parent / 'data/camera/practice'; RATES = (0.5, 1.0, 2.0)


def attack(m, k):
    r = np.random.default_rng([7, k]); n = len(m['t_nom']); a = r.uniform(0, 2 * np.pi, n)
    return m['t_nom'] * r.uniform(.2, .5, n), np.stack([np.cos(a), np.sin(a)], 1)


def record(k, how):
    p = places(8)[k]; old, new = (photo(H.parent / f"data/camera/{p['code']}_{y}.jpg", p['east'], p['north'], y) for y in (OLD, NEW))
    m = routes(k, 8); t0, way = attack(m, k); n = len(t0); method = dict(Edges=Edges, AI=AI)[how](old); out = {}
    for rate in (0.0, *RATES):
        cam = Camera(k, new, method, t0, way, rate, np.full(n, np.inf), dict(record=True, leak=1e-3)); look = cam.look
        # before the attack the photos are those of the normal flight; attacks on the first 4 routes, until 160 m off
        if rate: cam.look = lambda i, t, true, gps: look(i, t, true, gps) if i < 4 and t > t0[i] and np.linalg.norm(true - gps) < 160 else None
        simulate(m, dict(no_attack(n), t0=t0), np.random.default_rng(k), None, 600.0, gps=cam)
        for i in range(n if rate == 0 else 4):
            L = (out[f'0.0_{i}_t'], out[f'0.0_{i}_S']) if rate else None
            t = np.array([x[:2] for x in cam.log[i]]).reshape(-1, 2); q = np.array([np.full(FAR.shape, np.nan) if x[2] is None else x[2] for x in cam.log[i]], np.float16).reshape(-1, *FAR.shape)
            if rate: b = L[0][:, 0] <= t0[i]; t, q = np.concatenate([L[0][b], t]), np.concatenate([L[1][b], q])
            out[f'{rate}_{i}_t'], out[f'{rate}_{i}_S'] = t, q
    OUT.mkdir(exist_ok=True); np.savez(OUT / f'{how}_{k}.npz', **out); print(how, k, p['name'], 'photos', sum(len(v) for a, v in out.items() if a.endswith('_t')), flush=True)


def run(flights, beta, sigma, leak):
    out = []
    for t, S in flights:
        L = START(leak); d = []
        for s in S: L = update(L, None if np.isnan(s[0, 0]) else s, beta, sigma, leak); d.append(doubt(L))
        out.append(np.array(d))
    return out


def held(d, photos): return np.array([d[max(0, i - photos + 1):i + 1].min() if i >= photos - 1 else -np.inf for i in range(len(d))])


def score(job):
    how, beta, sigma, leak = job; Z = [np.load(OUT / f'{how}_{k}.npz') for k in range(8)]; rows = []; over = lambda z, i: z[f'2.0_{i}_t'][-1, 1] == 0      # flight ended before the attack
    F = {r: [(z[f'{r}_{i}_t'], z[f'{r}_{i}_S'].astype(np.float64)) for z in Z for i in range(8 if r == 0 else 4) if r == 0 or not over(z, i)] for r in (0.0, *RATES)}
    D = {r: run(f, beta, sigma, leak) for r, f in F.items()}
    for photos in (1, 2, 3):
        top = np.sort([held(d, photos).max() for d in D[0.0]])
        for bad in (0, 1, 2):                                 # normal flights the limit may ignore, so that one odd flight does not decide for a method
            limit = max(top[-1 - bad] * 1.1, top[-1 - bad] + .25, .25); off = {}      # below 0 the GPS position still fits best: never an alarm
            for r in RATES: off[r] = np.array([next(iter(t[(held(d, photos) > limit) & (t[:, 1] > 0), 1]), 999.) for (t, _), d in zip(F[r], D[r])])
            caught = [float((off[r] < LOST).mean()) for r in RATES]; false = int((top > limit).sum())
            # the best settings catch most; a false alarm costs 2 points, being 10 m further off at the alarm costs 1 point
            value = np.mean(caught) - .02 * false - .001 * np.mean([np.minimum(off[r], 200).mean() for r in RATES])
            rows.append((value, dict(beta=beta, sigma=sigma, leak=leak, photos=photos, limit=round(float(limit), 2)), [round(100 * c) for c in caught], [round(float(np.median(off[r]))) for r in RATES], false))
    return how, rows


def tune():
    """Same grid, same limit rule and same choice for both methods; writes settings.json."""
    from concurrent.futures import ProcessPoolExecutor
    jobs = [(h, b, s, l) for h in ('Edges', 'AI') for b, s, l in itertools.product((3, 5, 10, 20, 40), (3.0, 5.0, 8.0), (1e-2, 1e-4, 1e-6))]; best = {}
    with ProcessPoolExecutor(6) as ex: R = list(ex.map(score, jobs))
    for how in ('Edges', 'AI'):
        rows = sorted((r for h, q in R if h == how for r in q), key=lambda r: -r[0]); best[how] = rows[0][1]
        print(f'\n{how}: settings | % caught before {LOST:.0f} m | median metres off at the alarm, at {RATES} m/s | false alarms in 64 normal flights')
        for r in rows[:5]: print('  ', *r[1:], sep=' | ')
        print('   without ignoring any normal flight:', next(r for r in rows if r[4] == 0)[1:])
    (H / 'settings.json').write_text(json.dumps(best, indent=1))


if __name__ == '__main__':
    record(int(sys.argv[2]), sys.argv[3]) if sys.argv[1] == 'record' else tune()
