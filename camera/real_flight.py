"""Camera check on real recorded drone flights. See REAL_FLIGHT.md for the rules. The footage is real; the GPS attack is added by us.

python camera/real_flight.py practice     only the practice seconds: is the ground view right, does it land on the map?
python camera/real_flight.py METHOD       METHOD = Edges or AI: the test, once for each flight. It ran on a rented graphics card
python camera/real_flight.py summary      writes results_real_flight.md
"""
import functools
from concurrent.futures import ThreadPoolExecutor
from run_test import *                                # Once, and args: what was typed after the file name
import camera                                         # after run_test: camera puts visloc first, which has its own run_test.py
from flight_file import CACHE, Flight, web
SPEEDS, MARK, REACH = (1.0, 2.0), .75, 600           # REACH: metres of map loaded each way from its middle
AIRFIELD, ISLAND = (22.41611, 114.04269), (22.20598, 114.25960)            # latitude and longitude of the middle of each map
def lens(fx, fy, cx, cy, *bent): return np.array([[fx / 8, 0, cx / 8 - .5], [0, fy / 8, cy / 8 - .5], [0, 0, 1]]), np.array(bent)     # for pictures read at one eighth of their size
L1 = lens(1451.28, 1451.29, 1178, 1044, -.0572, .1209, .00124, -.00018, -.06327)               # from the calibration files of the dataset: HKairport,
L2 = lens(1444.43, 1444.34, 1178.3, 1044.1, -.053, .121, .00127, .00043, -.06495)              # HKisland
L3 = lens(1444.43, 1444.34, 1180, 1045.4, -.056, .118, .00122, .00064, -.0627)                 # and HK_GNSS
# file on Google Drive, its size in bytes, place, lens, first and last second of the test
FLIGHTS = dict(HKairport03=('1V2Z8eUuVOanpdZiga7LcskgzfJD3gEqn', 9080929458, AIRFIELD, L1, 100, 300),
    HKairport01=('1dj_7Htdb1rtRsiQ-HqcndrBxV4GOr_2H', 19900272121, AIRFIELD, L1, 105, 725), HKairport02=('1hxSdFyULhS2MlVG5Aba9YWFc9DambsuA', 11359145914, AIRFIELD, L1, 85, 400),
    HKairport_GNSS01=('1F61oziWPbeaqP5fFtuiqvl_3BvrvWwz0', 20181345330, AIRFIELD, L3, 120, 745), HKairport_GNSS02=('1OVFhhpkFReSy7j1AYIYQG4rbWL_ZRP-3', 11637475630, AIRFIELD, L3, 95, 410),
    HKairport_GNSS03=('1ORuC3xyi7yonIzD8mTmKDWRU0T6snu9n', 9756614351, AIRFIELD, L3, 125, 345),
    HKisland01=('1nhX7hGyjCaoIfqc2b3PhAaHHu2Vv8wOQ', 18839130084, ISLAND, L2, 125, 675), HKisland02=('1CPOE1y6fVz20f4tbFv44TWMatihb8JTZ', 11787624886, ISLAND, L2, 115, 395),
    HKisland03=('1Now3Dz8UIHkwya8YvoJYHzukEWEBAobB', 9459767048, ISLAND, L2, 125, 305), HKisland_GNSS01=('1YG22xjU6q-AECsizsrshgfgq0lUWDe7j', 20110103618, ISLAND, L3, 140, 700),
    HKisland_GNSS02=('1UDcZgElsNepsJXgE9Wx1djHrLNiNwqyP', 12085085081, ISLAND, L3, 115, 395), HKisland_GNSS03=('136xN27vdpUe88NugHhPKArZBveiYD3hj', 10040751440, ISLAND, L3, 85, 315))
FIRST = 'HKairport03'; MORE = [f for f in FLIGHTS if f != FIRST]           # the first flight was tested on its own; its result is used up
PRACTICE = dict(HKairport03=range(50, 101, 5), HKisland03=range(70, 121, 5))
MOUNT = 3                                            # quarter turns between the camera and the front of the drone; measured in practice, without the map


def scale(spot):
    """Metres in one degree to the north and to the east."""
    e = 0.00669438; w = 1 - e * np.sin(np.radians(spot[0])) ** 2; return np.radians(1) * 6378137 * (1 - e) / w ** 1.5, np.radians(1) * 6378137 / w ** .5 * np.cos(np.radians(spot[0]))


def metres(place, spot): n, e = scale(spot); return np.array([(place[1] - spot[1]) * e, (place[0] - spot[0]) * n])


def ground(jpg, tilt, height, lens):
    """The camera picture as if taken straight down with north up, in the size and scale of camera.view. A leaning drone looks to one side, so the view is centred
    on the ground it really sees: also returns how far that is from the drone (m east, north), and the part of the view the camera saw. The rest is mirrored ground."""
    img = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_REDUCED_COLOR_8); x, y, z, w = tilt; LENS, BENT = lens
    body = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)], [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)], [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])
    a = np.radians(90 * MOUNT); c, s = np.cos(a), np.sin(a)
    cam = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) @ np.array([[0, -1, 0], [-1, 0, 0], [0, 0, -1]]) @ body.T           # east-north-up to camera
    aim = cam.T @ np.linalg.inv(LENS) @ [img.shape[1] / 2, img.shape[0] / 2, 1]; aim = aim[:2] * height / -aim[2]
    c, r = np.meshgrid(np.arange(VIEW), np.arange(VIEW)); P = np.stack([aim[0] + (c - VIEW / 2) * RES, aim[1] + (VIEW / 2 - r) * RES, np.full(c.shape, -height)], -1).reshape(-1, 3)
    q = cv2.projectPoints(P, cv2.Rodrigues(cam)[0], np.zeros(3), LENS, BENT)[0].reshape(VIEW, VIEW, 2).astype(np.float32); h, w = img.shape[:2]
    seen = ((q >= 0) & (q <= (w - 1, h - 1))).all(-1).mean(); return cv2.remap(img, q[..., 0], q[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101), aim, seen


def stored_map(spot, zoom=18):
    """Aerial photo of the place, north up, RES metres per pixel. Only the part within REACH metres of the middle is loaded. Hong Kong Lands Department."""
    n = 256 * 2 ** zoom; px = lambda lon: (lon + 180) / 360 * n; py = lambda lat: (1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n
    d = (np.arange(PX) - PX / 2) * RES; north, east = scale(spot); X, Y = px(spot[1] + d / east), py(spot[0] - d / north); near = np.abs(d) <= REACH
    x0, x1, y0, y1 = (int(f(v[near]) // 256) for v in (X, Y) for f in (np.min, np.max)); big = np.zeros((256 * (y1 - y0 + 1), 256 * (x1 - x0 + 1), 3), np.uint8)
    def tile(p): return p, cv2.imdecode(np.frombuffer(web(f'https://mapapi.hkmapservice.gov.hk/gs/api/v1.0.0/xyz/imagery/WGS84/{zoom}/{p[0]}/{p[1]}.png'), np.uint8), cv2.IMREAD_COLOR)
    with ThreadPoolExecutor(3) as ex:
        for (x, y), t in ex.map(tile, [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]): big[256 * (y - y0):256 * (y - y0 + 1), 256 * (x - x0):256 * (x - x0 + 1)] = t
    return cv2.remap(big, *np.meshgrid((X - 256 * x0 - .5).astype(np.float32), (Y - 256 * y0 - .5).astype(np.float32)), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def moments(F, times):
    """Photo and measurements at each time. Height above the ground = height now minus height at the start: we assume flat ground."""
    with ThreadPoolExecutor(3) as ex: M = list(ex.map(F.at, times))
    floor = F.at(4)['truth'][2]
    for m in M: m['height'] = m['truth'][2] - floor
    return M


def recording(flight, times=None):
    """What the check gets to see, by second. Without times: the test part of the flight."""
    file, size, spot, lens, start, end = FLIGHTS[flight]; times = times or range(start, end + 1, 5); M = moments(Flight(file, size), times); out = {}
    for t, m in zip(times, M):
        v, aim, seen = ground(m['jpg'], m['tilt'], m['height'], lens); out[t] = dict(view=v, aim=aim, seen=seen, gps=metres(m['gps'], spot), truth=metres(m['truth'], spot))
    return out


def replay(photos, how, cfg, t0, angle, speed):
    """One attack on the recording, until the alarm or until the drone is really LOST metres from where it believes it is. The check itself is camera.Camera, unchanged."""
    camera.view = lambda img, pos, flight, shot: photos[shot]['view']; way = np.array([np.cos(angle), np.sin(angle)])
    cam = Camera(0, None, how, np.array([t0]), way[None], speed, np.full(1, np.inf), cfg); off = 0.0
    for t, p in photos.items():
        gps = p['gps'] + way * speed * max(0, t - t0); off = float(np.linalg.norm(gps - p['truth']))
        if off >= LOST or np.isfinite(cam.alarm[0]): break
        cam.look(0, t, p['truth'], gps + p['aim'])
    a = float(cam.alarm[0]); return dict(start=t0, angle=round(float(np.degrees(angle))), speed=speed, alarm=a if np.isfinite(a) else None, caught=bool(t0 <= a < np.inf), doubt=[float(x[2]) for x in cam.log[0]])


class QuickEdges(Edges):
    """The same numbers as camera.Edges, but the outlines of the map are drawn once instead of again for every photo, and those of a photo once instead of for every attack."""
    def __init__(s, map_img):
        s.a = PX // 2 - int(REACH / RES); s.full = edges.outlines(map_img[s.a:PX - s.a, s.a:PX - s.a], step=1); s.photo = {}
    def fit(s, v, c):
        o = (VIEW - 184) // 2; p = np.floor(c).astype(int) - K * CELL - VIEW // 2 - 8; n = 2 * (K * CELL + VIEW // 2 + 8) // edges.STEP - 1; r, q = (x - s.a + edges.STEP * np.arange(n) for x in p)
        assert min(r[0], q[0]) >= 0 and max(r[-1], q[-1]) < len(s.full), 'the flight leaves the loaded map'
        k = v.tobytes()
        if k not in s.photo: s.photo[k] = edges.outlines(v[o:o + 184, o:o + 184])
        return at(search.Area(s.full[r][:, q]).slide([s.photo[k]])[0], p - o + VIEW / 2 - c, edges.STEP)


prepared = functools.cache(lambda name, spot: dict(Edges=QuickEdges, AI=AI)[name](stored_map(spot)))          # one map for all flights over a place
def check(name, flight): return Once(prepared(name, FLIGHTS[flight][2])), json.loads((H / 'settings.json').read_text())[name]


def practice(name):
    """The practice seconds only. The returned numbers must be the same on every computer."""
    rows = []
    for flight, times in PRACTICE.items():
        photos = recording(flight, times); how, cfg = check(name, flight)
        for t, p in photos.items():
            c = p['gps'] + p['aim']; S = how.fit(p['view'], np.array([PX / 2 - c[1] / RES, PX / 2 + c[0] / RES])); r, c = np.unravel_index(S.argmax(), S.shape)
            print(f"{name}, {flight}, second {t}: the camera saw {p['seen']:.0%} of the view; best place on the map {np.hypot(c - K, K - r) * CELL * RES:.0f} m from the GPS position")
        rows += [replay(photos, how, cfg, times[0], a, v) for a, v in ((0, 0.0), *((np.pi / 2 * k, 1.0) for k in range(4)))]
    return rows


def test(name, flight):
    f = CACHE / f'{flight}_{name}.json'; start, end = FLIGHTS[flight][4:]
    if f.exists(): return print(f.name, 'exists: the test runs once')
    photos = recording(flight); how, cfg = check(name, flight); rows = [replay(photos, how, cfg, end, 0, 0.0)]
    rows += [replay(photos, how, cfg, round(t0), np.pi / 4 * k, v) for v in SPEEDS for t0 in np.linspace(start + 20, end - 120, 6) for k in range(8)]; print(f.name, 'done', flush=True)
    far = max(float(np.linalg.norm(p['gps'] - p['truth'])) for p in photos.values()); CACHE.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(dict(gps_error=far, rows=rows)))


def table():
    R = {(f, n): json.loads((CACHE / f'{f}_{n}.json').read_text()) for f in FLIGHTS for n in ('Edges', 'AI') if (CACHE / f'{f}_{n}.json').exists()}; mark = lambda ok: 'met' if ok else 'NOT met'
    got = lambda F, n, v: [r['caught'] for f in F for r in R[f, n]['rows'] if r['speed'] == v]; false = lambda f, n: R[f, n]['rows'][0]['alarm']; count = lambda F, n, v: f'{sum(got(F, n, v))} of {len(got(F, n, v))}'
    def delay(F, n): q = [r['alarm'] - r['start'] for f in F for r in R[f, n]['rows'] if r['speed'] == 1 and r['caught']]; return f'{np.median(q):.0f} s' if q else 'none caught'
    def verdict(F):
        quiet, share = all(false(f, 'AI') is None for f in F), np.mean(got(F, 'AI', 1.0)); return (f"**{'PASS' if quiet and share >= MARK else 'FAIL'}.** The AI had to stay quiet with honest GPS ({mark(quiet)}) "
            f"and catch at least {MARK:.0%} of the attacks at 1 m/s ({mark(share >= MARK)}: {share:.0%}). Middle delay of the alarm at 1 m/s: AI {delay(F, 'AI')}, edge matching {delay(F, 'Edges')}.")
    def rows(F):
        L = ['| Flight | AI: honest GPS | AI: 1 m/s | AI: 2 m/s | Edge matching: honest GPS | Edge matching: 1 m/s | Edge matching: 2 m/s |', '|---|---|---|---|---|---|---|']
        for f in F: L.append(f'| {f} | ' + ' | '.join(' | '.join(['no alarm' if false(f, n) is None else f'FALSE ALARM at {false(f, n):.0f} s', *(count([f], n, v) for v in SPEEDS)]) for n in ('AI', 'Edges')) + ' |')
        if len(F) > 1: L.append('| **Together** | ' + ' | '.join(' | '.join([f'false alarms: {sum(false(f, n) is not None for f in F)}', *(count(F, n, v) for v in SPEEDS)]) for n in ('AI', 'Edges')) + ' |')
        return L
    L = ['# Camera check on real flights: results', '', 'Real drone footage and real maps. **The faked GPS was added by us, and all attacks on a flight use the same recording.** The numbers are attacks caught. Rules and limits: REAL_FLIGHT.md.']
    for title, F in (('First flight, over an airfield', [FIRST]), ('Later flights over the same airfield', [f for f in MORE if FLIGHTS[f][2] == AIRFIELD]), ('Island, a new place', [f for f in MORE if FLIGHTS[f][2] == ISLAND])):
        lost = [f for f in F if not {(f, 'AI'), (f, 'Edges')} <= set(R)]; F = [f for f in F if f not in lost]
        if F: L += ['', f'## {title}', '', 'Not all flights were run, so no pass or fail.' if lost else verdict(F), '', *rows(F)] + (['', f"Not run: {', '.join(lost)}."] if lost else [])
    L += ['', f"The honest GPS was at most {max(r['gps_error'] for r in R.values()):.1f} m off. Footage: MARS-LVIG dataset, University of Hong Kong (CC BY-NC-SA 4.0). Map: Aerial Photograph from Lands Department, Hong Kong, through the CSDI Portal."]
    return '\n'.join(L) + '\n'


def summary(): (H / 'results_real_flight.md').write_text(table(), encoding='utf8'); print(table())


if __name__ == '__main__': dict(practice=lambda: print(json.dumps([practice(n) for n in ('Edges', 'AI')])), summary=summary, **{n: lambda n=n: [test(n, f) for f in MORE] for n in ('Edges', 'AI')})[args[0]]()
