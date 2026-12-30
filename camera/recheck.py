"""After the test, exploratory: recount with separate code, and does the AI's lead depend on where the alarm limit sits?
Run: python camera/recheck.py"""
import json, pathlib
import numpy as np
H = pathlib.Path(__file__).resolve().parent; T = H.parent / 'data/camera/test'; cfg = json.loads((H / 'settings.json').read_text())
R = {h: [r for k in range(8, 32) for r in json.loads((T / f'{h}_{k}.json').read_text())] for h in ('Edges', 'AI')}


def first(r, limit, photos):
    """Seconds until the doubt has been above the limit for this many photos in a row (photos come every 5 s)."""
    n = 0
    for j, d in enumerate(r['doubt']):
        n = n + 1 if d > limit else 0
        if n >= photos: return 5.0 * (j + 1)
    return np.inf


caught = lambda r, ta: r['t0'] <= ta and r['rate'] * (ta - r['t0']) < 100
for h in R:                                        # frozen limits: must give the camera's own alarm times and the published share
    c = cfg[h]; assert all(first(r, c['limit'], c['photos']) == r['camera'] for r in R[h]), h
    a = [caught(r, min(r['guard'], r['camera'])) for r in R[h] if r['rate'] == 1.0]; print(h, 'recount at 1 m/s:', sum(a), 'of', len(a))
place = np.random.default_rng(0).integers(8, 32, (4000, 24))
print('\nLower limits, same test flights: % caught by the camera alone at 0.5 / 1 / 2 m/s, for a given share of normal flights with a false alarm')
for share in (0, .02, .05, .10):
    out = {}
    for h in R:
        n = cfg[h]['photos']; normal = [r for r in R[h] if r['rate'] == 0]; best = cfg[h]['limit']
        for limit in np.arange(cfg[h]['limit'], -8, -.02):
            if np.mean([np.isfinite(first(r, limit, n)) and not np.isfinite(r['guard']) for r in normal]) > share + 1e-9: break
            best = limit
        out[h] = best, [np.array([[r['place'], caught(r, first(r, best, n))] for r in R[h] if r['rate'] == v], float) for v in (.5, 1., 2.)]
    lead = []
    for v in (1, 2):
        a, e = (np.array([out[h][1][v][out[h][1][v][:, 0] == k, 1].mean() for k in range(8, 32)]) for h in ('AI', 'Edges')); d = (a - e)[place - 8].mean(1)
        lead.append(f'{100 * (a - e).mean():+.0f} ({100 * np.quantile(d, .025):+.0f} to {100 * np.quantile(d, .975):+.0f})')
    print(f'up to {share:.0%}: ' + ' | '.join(f"{h} limit {out[h][0]:.2f}: " + ' / '.join(f'{100 * x[:, 1].mean():.0f}' for x in out[h][1]) for h in R) + f' | AI minus edges, points (95% interval): 1 m/s {lead[0]}, 2 m/s {lead[1]}')
P = json.loads((H / 'places.json').read_text(encoding='utf8'))['used']
print('\nAI, 1 m/s, not caught:', [(P[r['place']]['name'][7:], r['flight'], 'guard false alarm before the attack' if r['guard'] < r['t0'] else 'camera alarm before the attack' if r['camera'] < r['t0'] else 'too late' if np.isfinite(r['camera']) else 'no alarm') for r in R['AI'] if r['rate'] == 1 and not caught(r, min(r['guard'], r['camera']))])
q = [r for r in R['AI'] if r['rate'] == 1 and r['t0'] <= r['camera'] <= r['guard'] and r['camera'] - r['t0'] < 100]; f = np.array([r['from_home'] for r in q])
print('AI, 1 m/s, caught by the camera:', len(q), '| ends within 25 m of home', (f <= 25).sum(), '| more than 100 m away', [(P[r['place']]['name'][7:], round(r['from_home']), 'landed' if r['ended'] else 'still flying after 10 min') for r in q if r['from_home'] > 100])

print('\nReal footage: attacks caught with the frozen limit, and with the lowest limit that gives no false alarm on the 12 flights')
for h in R:
    F, n = [json.loads(f.read_text())['rows'] for f in sorted((H.parent / 'data/camera/real').glob(f'HK*_{h}.json'))], cfg[h]['photos']; assert len(F) == 12

    def alarm(rows, r, limit):                     # rows[0] is the flight with honest GPS, which ends at its `start`; first() counts from 5 s
        return rows[0]['start'] - 5 * len(rows[0]['doubt']) + first(r, limit, n)
    assert all(alarm(f, r, cfg[h]['limit']) == (r['alarm'] or np.inf) for f in F for r in f), h
    best = cfg[h]['limit']
    for limit in np.arange(best, -9, -.05):
        if any(np.isfinite(alarm(f, f[0], limit)) for f in F): break
        best = limit
    for limit in (cfg[h]['limit'], best):
        got = [[r['start'] <= alarm(f, r, limit) < np.inf for f in F for r in f if r['speed'] == v] for v in (1, 2)]; print(f'{h} limit {limit:.2f}: 1 m/s {sum(got[0])}, 2 m/s {sum(got[1])} of {len(got[1])}')
