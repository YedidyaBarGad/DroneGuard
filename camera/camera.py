"""Camera check against faked GPS: does the ground below look like the map at the position GPS reports? See PROTOCOL.md.

Real aerial photos (©swisstopo), simulated flights. The map on board is the photo of 2020 or earlier; the camera view is cut
from the newest photo of the same place, with camera faults added by us. The GPS attack exists only in our own simulator.
Self-check: python camera/camera.py
"""
import json, pathlib, sys, urllib.request
import cv2, numpy as np
H = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(H.parent / 'visloc'), str(H.parent / 'droneguard')]
import edges, search
from sim import DT, HOLD_S, gen_missions, no_attack
RES, PX = 0.6, 3334                       # metres per pixel, pixels per side: each place is 2 x 2 km
VIEW, CROP = 200, 182                     # camera view (120 m) and the part of it that is compared, pixels
CELL, K = 7, 38                           # offsets tried: every 7 pixels (4.2 m), up to 38 steps (160 m) each way
EVERY, NEAR, LOST = 5.0, 25.0, 100.0      # seconds between photos; closer than this counts as "at the GPS position"; "caught" limit (m)
OLD, NEW = 2020, 2026
_d = np.arange(-K, K + 1) * CELL * RES
FAR = np.hypot(_d[:, None], _d[None]) > NEAR


# ---- places ----
def get(url): return urllib.request.urlopen(url, timeout=60).read()


def photo(path, east, north, year):
    """Aerial photo around a point of the Swiss grid (LV95), north up. Downloaded only if the file is missing."""
    if not path.exists():
        r = PX * RES / 2
        b = get('https://wms.geo.admin.ch/?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=ch.swisstopo.swissimage-product&STYLES=&CRS=EPSG:2056'
                f'&BBOX={east - r:.1f},{north - r:.1f},{east + r:.1f},{north + r:.1f}&WIDTH={PX}&HEIGHT={PX}&FORMAT=image/jpeg&TIME={year}')
        assert b[:2] == b'\xff\xd8', f'no photo came back: {b[:200]}'
        path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(b)
    return cv2.imread(str(path))


def places(n):
    """The first n places, chosen by the rule in PROTOCOL.md. The list is kept in places.json, so a second call repeats nothing."""
    f = H / 'places.json'; log = json.loads(f.read_text(encoding='utf8')) if f.exists() else dict(tried=0, used=[], skipped=[])
    codes = np.random.default_rng(2026).integers(1000, 9700, 5000)
    while len(log['used']) < n:
        code = int(codes[log['tried']]); log['tried'] += 1
        hit = [r['attrs'] for r in json.loads(get(f'https://api3.geo.admin.ch/rest/services/api/SearchServer?searchText={code}&type=locations&origins=zipcode&sr=2056'))['results']]
        hit = [a for a in hit if a['label'].startswith(f'<b>{code} ')]
        if not hit: continue                                                        # no such postcode
        e, north = hit[0]['y'], hit[0]['x']; name = hit[0]['label'][3:-4]; why = None
        if float(json.loads(get(f'https://api3.geo.admin.ch/rest/services/height?easting={e}&northing={north}&sr=2056'))['height']) > 800: why = 'above 800 m'
        elif any(np.hypot(e - p['east'], north - p['north']) < 5000 for p in log['used'] + [dict(east=2574449, north=1205571)]): why = 'near an earlier place or the demo place'
        else:
            a, b = (photo(H.parent / f'data/camera/{code}_{y}.jpg', e, north, y) for y in (OLD, NEW))
            if any((i.min(2) >= 254).mean() > .01 or (i.max(2) <= 1).mean() > .01 for i in (a, b)): why = 'photo incomplete'
            elif np.abs(a.astype(int) - b).mean() < 2: why = 'same photo for both years'
        log['skipped' if why else 'used'].append(dict(code=code, name=name, east=e, north=north, **(dict(why=why) if why else {})))
        f.write_text(json.dumps(log, indent=1, ensure_ascii=False), encoding='utf8')
    return log['used'][:n]


def routes(k, n):
    """n random routes at place number k, at most 1400 m across, with the middle of each route on the middle of the photo."""
    m = gen_missions(200, np.random.default_rng([2026, k])); lo, hi = m['wps'].min(1), m['wps'].max(1)
    pick = np.flatnonzero((hi - lo).max(1) <= 1400)[:n]; assert len(pick) == n
    m = {key: v[pick] for key, v in m.items()}; m['wps'] = m['wps'] - ((lo + hi) / 2)[pick, None]
    return m


# ---- what the drone sees ----
def view(img, pos, flight, shot):
    """Camera photo at the true position (metres east and north of the middle), north up according to the compass. None = outside our photo."""
    f, s = np.random.default_rng([*flight, 0]), np.random.default_rng([*flight, 1, shot])
    turn, zoom = np.radians(f.normal(0, 3)), 1 + f.normal(0, .04)
    gamma, gain, tint = np.exp(f.normal(0, .25)), f.uniform(.75, 1.2), f.uniform(.9, 1.1, 3)
    c = np.array([PX / 2 + pos[0] / RES, PX / 2 - pos[1] / RES]) + s.normal(0, 2 / RES, 2)
    if (np.abs(c - PX / 2) > PX / 2 - 120).any(): return None
    A = zoom * np.array([[np.cos(turn), -np.sin(turn)], [np.sin(turn), np.cos(turn)]])
    v = cv2.warpAffine(img, np.c_[A, c - A @ [VIEW / 2, VIEW / 2]], (VIEW, VIEW), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    v = cv2.GaussianBlur(v, (0, 0), s.uniform(.3, 1.2)).astype(np.float32) / 255
    return np.clip(255 * gain * tint * v ** gamma + s.normal(0, 4, v.shape), 0, 255).astype(np.uint8)


def empty(v):
    """Nothing to recognise, such as open water: contrast left after smoothing away the camera noise, relative to brightness.
    0.04 comes from the practice places: below it both methods were guessing."""
    g = cv2.GaussianBlur(cv2.cvtColor(v, cv2.COLOR_BGR2GRAY).astype(np.float32), (0, 0), 3)[9:-9, 9:-9]; return g.std() < .04 * g.mean()



def moved(a, b, M=40):
    """How far the drone moved between two photos a second apart, metres east and north. Not AI. None = no clear match, such as over open water."""
    a, b = (cv2.GaussianBlur(cv2.cvtColor(v, cv2.COLOR_BGR2GRAY), (0, 0), 1).astype(np.float32) for v in (a, b))
    _, top, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(b, a[M:-M, M:-M], cv2.TM_CCOEFF_NORMED)); return np.array([M - x, y - M]) * RES if top > .5 else None


# ---- how well the view fits the map at every offset ----
def cut(A, start, size):
    """Square cut-out; beyond the edge the last row or column repeats."""
    r, c = (np.clip(np.arange(a, a + size), 0, n - 1) for a, n in zip(start, A.shape)); return A[r][:, c]


def at(M, first, step):
    x = ((np.arange(-K, K + 1) * CELL - np.asarray(first)[:, None]) / step).astype(np.float32)
    return cv2.remap(M, *np.meshgrid(x[1], x[0]), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


class Edges:                                                             # not AI
    def __init__(s, map_img): s.map = map_img
    def fit(s, v, c):
        o = (VIEW - 184) // 2; p = np.floor(c).astype(int) - K * CELL - VIEW // 2 - 8
        S = search.Area(edges.outlines(cut(s.map, p, 2 * (K * CELL + VIEW // 2 + 8)))).slide([edges.outlines(v[o:o + 184, o:o + 184])])[0]
        return at(S, p - o + VIEW / 2 - c, edges.STEP)


class AI:                                                                # DINOv2-small, unchanged
    net = None
    def __init__(s, map_img, threads=1):
        AI.net = AI.net or search.Dino(threads); s.map = AI.net.map(map_img)
    def fit(s, v, c):
        o = (VIEW - CROP - CELL) // 2; two = (o + CELL, o)               # half-patch shifts give a 7-pixel grid instead of 14
        T = list(AI.net.run([v[a:a + CROP, b:b + CROP] for a in two for b in two]))
        r = np.floor((c - K * CELL - VIEW / 2) / 14).astype(int) - 1; n = 2 * K * CELL // 14 + CROP // 14 + 4
        S = search.Area(cut(s.map, r, n)).slide(T); q = S.shape[1]
        M = S.reshape(2, 2, q, q).transpose(2, 0, 3, 1).reshape(2 * q, 2 * q)
        return at(M.copy(), 14 * r - two[0] + VIEW / 2 - c, CELL)


# ---- evidence over the flight ----
START = lambda leak: np.where(FAR, np.log(leak), 0.0)


def update(L, S, beta, sigma, leak):
    """L: log evidence for every offset between the true and the GPS position. S: fit of the newest photo, None = no usable photo."""
    P = cv2.GaussianBlur(np.exp(L - L.max()), (0, 0), sigma / (CELL * RES), borderType=cv2.BORDER_CONSTANT)
    L = np.log(P / P.max() + leak)
    return L if S is None else L + beta * S


doubt = lambda L: L[FAR].max() - L[~FAR].max()                            # above 0: some place away from the GPS position fits better


class Camera:
    """Goes into sim.simulate(gps=...). Carries the simulated GPS attack and, if how is given, the camera check that looks for it."""
    def __init__(s, place, img, how, t0, way, rate, respond_at, cfg):
        s.place, s.img, s.how, s.t0, s.way, s.rate, s.respond_at, s.cfg = place, img, how, t0, way, rate, respond_at, cfg
        n = len(t0); s.blind = np.zeros(n, bool)                         # alarm raised: this drone ignores GPS from now on
        s.here, s.jump = np.zeros((n, 2)), np.zeros((n, 2))              # where it then believes it is, and how far that was from the GPS position
        s.last, s.at = [None] * n, np.zeros((n, 2))                      # its newest photo, and where it believed it was then
        s.alarm = np.full(n, np.inf); s.L = [START(cfg['leak'])] * n if how else None
        s.over = np.zeros(n, int); s.log = [[] for _ in range(n)]
    def __call__(s, t, pos, done, own):
        fake = s.way * (s.rate * np.maximum(0, t - s.t0))[:, None]; speed = s.way * (s.rate * (t >= s.t0))[:, None]
        s.here[s.blind] += own[s.blind] * DT                             # own movement without GPS: first a guess from airspeed and wind,
        for i in np.flatnonzero(s.blind & ~done) if t % 1 == 0 else (): s.step(i, t, pos[i])          # then measured, photo against photo
        if s.how and t > 0 and t % EVERY == 0:
            for i in np.flatnonzero(~done): s.look(i, t, pos[i], s.here[i] if s.blind[i] else pos[i] + fake[i])
        home = (t >= s.respond_at + HOLD_S)[:, None]                     # hold first (at the old GPS position), then fly home by camera position
        return np.where(s.blind[:, None], s.here - pos - s.jump * ~home, fake), speed, s.blind
    def step(s, i, t, true):
        v = view(s.img, true, (s.place, i), int(t)); d = None if v is None or s.last[i] is None else moved(s.last[i], v)
        if d is not None: s.here[i] = s.at[i] + d
        s.last[i], s.at[i] = v, s.here[i]
    def look(s, i, t, true, guess):                                      # guess: the GPS position, after the alarm the drone's own estimate
        v = view(s.img, true, (s.place, i), int(t)); S = None
        if v is not None and not empty(v): S = s.how.fit(v, np.array([PX / 2 - guess[1] / RES, PX / 2 + guess[0] / RES]))
        if 'record' in s.cfg: s.log[i].append((t, np.linalg.norm(true - guess), S)); return
        L = s.L[i] = update(s.L[i], S, *(s.cfg[k] for k in ('beta', 'sigma', 'leak'))); d = doubt(L)
        s.log[i].append((t, float(np.linalg.norm(true - guess)), float(d)))
        s.over[i] = s.over[i] + 1 if d > s.cfg['limit'] else 0
        if s.over[i] >= s.cfg['photos'] and not np.isfinite(s.alarm[i]): s.alarm[i] = t; s.respond_at[i] = min(s.respond_at[i], t)
        if np.isfinite(s.alarm[i]):                                      # from now on keep the best place in the middle of the search
            r, c = np.unravel_index(L.argmax(), L.shape); move = np.array([c - K, K - r]) * CELL * RES
            if not s.blind[i]: s.blind[i], s.here[i], s.jump[i], s.last[i], s.at[i] = True, guess, move, v, guess
            s.here[i] += move; s.at[i] += move
            s.L[i] = cv2.warpAffine(L, np.float64([[1, 0, K - c], [0, 1, K - r]]), L.shape, borderValue=float(L.min()))


def selftest(map_img, new_img):
    """Offsets must come out where we put them, for both methods, on a place that is in neither the practice nor the test set."""
    for how in (Edges(map_img), AI(map_img)):
        err = []
        for j, off in enumerate(np.array([[0, 0], [60, 0], [0, 60], [-90, 40], [30, -120], [-50, -50]])):
            true = np.array([-200. + 70 * j, 150 - 60 * j]); gps = true - off
            for img in (map_img, new_img):
                S = how.fit(view(img, true, (999, j), 5), np.array([PX / 2 - gps[1] / RES, PX / 2 + gps[0] / RES]))
                r, c = np.unravel_index(S.argmax(), S.shape); err.append(np.linalg.norm(np.array([c - K, K - r]) * CELL * RES - off))
        print(type(how).__name__, 'errors in metres, same photo / newer photo:', np.round(err[::2], 1), np.round(err[1::2], 1))
        assert max(err[::2]) < 12
    a, b = (np.array(p) for p in ((40., -60.), (49., -52.))); d = moved(*(view(new_img, p, (999, 9), j) for j, p in enumerate((a, b)))); assert np.linalg.norm(d - (b - a)) < 10
    r = np.random.default_rng(0); water = r.normal(60, 4, (VIEW, VIEW, 3)); shore = water.copy(); shore[:, 150:] += 60
    assert empty(water.astype(np.uint8)) and not empty(shore.astype(np.uint8)) and moved(water.astype(np.uint8), r.normal(60, 4, water.shape).astype(np.uint8)) is None
    S = np.zeros_like(FAR, float); S[K + 20, K] = 1; L = START(1e-3)       # evidence away from GPS must win over time, no photo must not
    for _ in range(9): L = update(L, None, 5, 5, 1e-3)
    assert doubt(L) <= 0
    for _ in range(9): L = update(L, S, 5, 5, 1e-3)
    assert doubt(L) > 0 and L.argmax() == S.argmax()


if __name__ == '__main__':
    selftest(*(photo(H.parent / f'data/camera/ins_{y}.jpg', 2574449, 1205571, y) for y in (OLD, NEW)))
