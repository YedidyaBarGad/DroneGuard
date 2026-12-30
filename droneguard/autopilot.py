"""Does the simulated drone hold its route like real ones? Compares sim.py with the real PX4 flights in data/px4_1hz.npz.
Run: python autopilot.py     (needs the real flights: public PX4 Flight Review logs, CC-BY, not included here) writes autopilot.md

Pass mark, written before any version was tried (27 Dec 2026): on straight parts of the route, the middle simulated flight must lie between the
middle real flight and the start of the worse tenth of real flights, for the typical distance, the 95% point and the worst moment."""
import pathlib
import numpy as np
H = pathlib.Path(__file__).resolve().parent
from sim import gen_missions, no_attack, project, route_geom, simulate

NAMES = ('Typical distance off route', '95% point of the flight', 'Worst moment')
stats = lambda e: (np.median(e), np.quantile(e, .95), e.max())


def real():
    z, rows, air = np.load(H.parent / 'data/px4_1hz.npz'), [], []
    for key in z.files:
        X = z[key]                                                      # columns: 2 = distance off the planned position (m), 3 = speed (m/s), 4 = turn (rad/s)
        turning = np.convolve(np.abs(X[:, 4]) > .05, np.ones(11), 'same') > 0
        straight = ~turning & (X[:, 3] > .5)
        if np.median(X[:, 3]) >= .5 and straight.sum() >= 30:
            rows.append(stats(np.abs(X[straight, 2]))); air.append(key.split('|')[1])
    air = np.array(air); weight = np.array([1 / (air == a).sum() for a in air])                  # every aircraft counts the same
    def point(x, p):
        o = np.argsort(x); return x[o][np.searchsorted(np.cumsum(weight[o]) / weight.sum(), p)]
    rows = np.array(rows)
    return [[point(rows[:, k], p) for k in range(3)] for p in (.5, .9)], len(rows), len(set(air))


def simulated(n=600):
    m = gen_missions(n, np.random.default_rng(9101)); g = route_geom(m['wps'])
    L = simulate(m, no_attack(n), np.random.default_rng(9102), tmax=600.0)
    p = project(L['pos'], g); corners = np.concatenate([np.zeros((n, 1)), np.cumsum(g['ln'], 1)], 1)
    past = p['arc'][..., None] - corners[:, None]
    straight = L['valid'] & (np.where(past > 0, past, -2 * past).min(2) > 30)                    # not within 30 m after or 15 m before a corner
    return np.array([stats(np.abs(p['xt'][i, straight[i]])) for i in range(n) if straight[i].sum() >= 30]), np.linalg.norm(m['wind_base'], axis=1)


if __name__ == '__main__':
    (low, high), flights, aircraft = real(); S, _ = simulated(); mid = np.median(S, 0)
    ok = [a <= x <= b for a, x, b in zip(low, mid, high)]
    T = ['# Does the simulated drone hold its route like real ones?', '',
         f'{flights} real flights from the public PX4 Flight Review logs (CC-BY), {aircraft} aircraft, against {len(S)} simulated flights without an attack. Straight parts of the route only.', '',
         '| | Real, middle flight | Real, worse tenth starts at | Simulated, middle flight | Within |', '|---|---|---|---|---|',
         *(f'| {n} | {a:.2f} m | {b:.2f} m | {x:.2f} m | {"yes" if k else "NO"} |' for n, a, b, x, k in zip(NAMES, low, high, mid, ok)), '',
         f'**{"PASS" if all(ok) else "FAIL"}** by the pass mark at the top of [autopilot.py](autopilot.py).', '',
         'What this does not show: the wind in the real flights is not known, they were slower (about 5 m/s against 10 m/s), and their distance off route comes from the',
         "drone's own position estimate. Turns are left out, because the logs do not say where the route's corners are."]
    (H / 'autopilot.md').write_text('\n'.join(T) + '\n', encoding='utf8', newline='\n'); print('\n'.join(T))
