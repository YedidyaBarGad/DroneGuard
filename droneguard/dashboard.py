"""Demo dashboard: replays one simulated delivery in five situations, with and without the guard. All flights SIMULATED.

Run: python dashboard.py [seed]     writes dashboard*.html: one file, no server, no internet. Double-click to open.
It also writes the same flights as a drone log for the rules in rules/ (alarms*.jsonl), and what really happened in each (alarms*_answers.jsonl).
The page only plays back what the Python code computed; the detectors and cause rules are not repeated in it.
The map is a real aerial photo (©swisstopo, free to use with that credit). The simulator knows no buildings or hills; only the camera check
(../camera) looks at the ground, comparing the newest photo with one from 2020 or earlier. That part takes a few minutes.
"""
import base64, json, os, pathlib, sys, urllib.request
from datetime import datetime, timezone
import cv2, numpy as np
import layers
from investigate import CAUSES, FLIGHT, fly_cases, investigate, log_lines, utc
from sim import HOLD_S, no_attack
sys.path.append(str(pathlib.Path(__file__).resolve().parent.parent / 'camera'))
import camera

# case in investigate.py: (title, what the test harness does)
SCENES = {
    'No attack': ('Normal delivery', 'No attack. The drone flies its route in wind and gusts.'),
    'Has the key: shifts the route': (
        'Stolen key', 'From {t0:.0f} s, correctly signed commands slowly move the route sideways, 0.2 m further every second.'),
    'Drone drifts, commands look right': (
        'Hidden drift', 'From {t0:.0f} s the drone slowly drifts sideways, 0.2 m further every second, while its commands still look right.'),
    'Drone drifts behind forged commands, link cut after 10 s': (
        'Drift, link cut', 'The same drift from {t0:.0f} s, hidden behind forged commands. The radio link is cut at {cut:.0f} s.'),
    'GPS position faked': (
        'Link cut, faked GPS', 'Link cut at {cut:.0f} s. From {t0:.0f} s the GPS slides 1 m further every second. Only the camera check notices.'),
}


def scene(c, i):
    """Everything the page needs for flight i of case c. Lists have one entry per second."""
    title, what = SCENES[c['name']]
    ev, verdict, m = c['events'][i], [v for v in c.get('verdict', []) if v], c['flown']['m']
    t0 = float(c['t0'][i]) if c['attacked'] else None
    cut = next((t for t, source, _ in ev if source == 'link'), None)
    out = dict(title=title, what=what.format(t0=t0, cut=cut) if c['attacked'] else what, t0=t0, cut=cut,
               alarm=float(c['ta'][i]) if np.isfinite(c['ta'][i]) else None, right=verdict.count('right'), of=len(verdict),
               route=m['wps'][i].round(1).tolist(), checks={}, refusals=sorted(t for t, source, text in ev if source == 'gate' and not text.startswith('accepted')))
    for key in ('flown', 'base'):
        ok = c[key]['valid'][i]
        assert not ok[-1], 'the flight never ended'
        logs = c[key]['logs']
        out[key] = dict(pos=logs['pos'][i][ok].round(1).tolist(), off=np.abs(logs['true_xt'][i][ok]).round(1).tolist(), mode=logs['mode'][i][ok].tolist())
    for source, (fn, limit), _ in c['sources']:
        out['checks'][source] = dict(limit=float(limit), now=fn(c['flown'])[i][c['flown']['valid'][i]].round(2).tolist())
    limit, looks = c['camera']
    now = [next((d for t, d in reversed(looks) if t <= s), -99.0) for s in range(len(out['flown']['pos']))]      # one photo every 5 s
    out['checks']['camera'] = dict(limit=limit, now=np.round(now, 2).tolist())
    if 'gps' in c:
        out['flown']['gps'] = c['gps'].round(1).tolist()
        out['view'] = c['view']
    # what the investigation says after each event, so the page needs no rules of its own
    out['steps'] = [(t, *investigate([x for x in ev if x[0] <= t])) for t in sorted({x[0] for x in ev})]
    return out


def picture(img):
    """An image for the page, with a cross in the middle."""
    img = np.ascontiguousarray(img)
    for color, width in (((0, 0, 0), 4), ((255, 255, 255), 2)):
        cv2.drawMarker(img, (camera.VIEW // 2, camera.VIEW // 2), color, cv2.MARKER_CROSS, 22, width)
    return 'data:image/jpeg;base64,' + base64.b64encode(cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1]).decode()


def add_camera(cases, i):
    """Flies flight i again in every situation with the camera check on, and adds the link cut with faked GPS. All flights of the batch are simulated, so that
    the wind stays the same, but only flight i takes photos."""
    m = cases['No attack']['flown']['m']
    n, seed = len(m['wps']), layers.SEED + 1000
    middle = (m['wps'][i].max(0) + m['wps'][i].min(0)) / 2
    east, north = HOME + middle
    old, new = (camera.photo(camera.H.parent / f'data/camera/demo{layers.SUF}_{y}.jpg', east, north, y) for y in (camera.OLD, camera.NEW))
    how, cfg = camera.AI(old, 6), json.loads((camera.H / 'settings.json').read_text())['AI']
    angle = np.random.default_rng([7, layers.SEED]).uniform(0, 2 * np.pi)
    way = np.tile([np.cos(angle), np.sin(angle)], (n, 1))
    shift = cases['Has the key: shifts the route']
    t0, honest = shift['t0'], no_attack(n)

    def fly(atk, rate, respond, check=True):
        cam = camera.Camera(10 ** 6, new, how if check else None, t0, way, rate, respond, cfg)
        look, cam.seen = cam.look, []

        def only_i(j, t, true, guess):
            if j == i:
                cam.seen.append((t, true.copy(), guess.copy()))
                look(j, t, true, guess)
        cam.look = only_i
        return layers.fly(m, atk, seed, respond, gps=lambda t, pos, done, own: cam(t, pos - middle, done, own)), cam

    for c in cases.values():
        before = c['flown']
        c['flown'], cam = fly(before['atk'], 0.0, c['ta'].copy())
        assert not np.isfinite(cam.alarm[i]), f"{c['name']}: the camera raised a false alarm"      # honest GPS: the flight must stay the same
        assert np.array_equal(c['flown']['logs']['pos'][i][c['flown']['valid'][i]], before['logs']['pos'][i][before['valid'][i]])
        c['camera'] = cfg['limit'], [(t, d) for t, _, d in cam.log[i]]
    atk = dict(honest, t0=t0)
    base, _ = fly(atk, 1.0, np.full(n, np.inf), check=False)
    respond = np.full(n, np.inf)
    respond[i] = ta = layers.first_alarm(base, [(fn, limit) for _, (fn, limit), _ in shift['sources']])[i]
    flown, cam = fly(atk, 1.0, respond)
    metres = np.linalg.norm(cam.jump[i])
    alarm = cam.alarm[i]
    assert alarm < ta, 'the camera did not notice the faked GPS first'
    ok = flown['valid'][i]
    home = np.linalg.norm(flown['logs']['pos'][i][ok][-1] - m['wps'][i, 0])
    end = flown['time'][ok].max()
    # what the AI compared, up to the alarm: each photo with the map at the GPS position, and at the end with the map at the place it found
    ground = lambda p: camera.cut(old, np.round([camera.PX / 2 - p[1] / camera.RES, camera.PX / 2 + p[0] / camera.RES]).astype(int) - camera.VIEW // 2, camera.VIEW)
    seen = [x for x in cam.seen if x[0] <= alarm]
    view = dict(frames=[(picture(camera.view(new, true, (10 ** 6, i), int(t))), picture(ground(gps))) for t, true, gps in seen], found=picture(ground(seen[-1][2] + cam.jump[i])),
                metres=round(float(metres)), every=camera.EVERY)
    # what the attacker makes GPS show, to both drones: the planned route up to the delivery. After the alarm the guard no longer reads it
    there = base['valid'][i]
    gps = base['logs']['pos'][i][there] + way[i] * np.maximum(0, base['time'][there] - t0[i])[:, None]
    # the link goes first, so that the result does not depend on when we cut it; like in the other scene, the cut is only an entry in the log
    events = [(t0[i] - layers.LINK_CUT, 'link', 'link lost'), (alarm, 'camera', f'camera: the ground fits a place {metres:.0f} m from the GPS position'), (alarm, 'guard', 'guard: holds position'),
              (alarm + HOLD_S, 'guard', 'guard: flies home by camera, not by GPS'), (end, 'guard', f'guard: lands, really {home:.0f} m from home')]
    cases['GPS position faked'] = dict(name='GPS position faked', attacked=True, base=base, flown=flown, t0=t0, ta=respond, events={i: events}, sources=shift['sources'],
                                       camera=(cfg['limit'], [(t, d) for t, _, d in cam.log[i]]), gps=gps, view=view)


DELIVERY = 64                    # one of the 75 test flights; the same as before the autopilot was fixed, so the photos still fit
HOME = (2574449.4, 1205571.95)   # where we put the start of the route: a lawn in Ins, Switzerland (Swiss grid LV95, metres)


def aerial(scenes):
    """The area around all flights as (west, south, east, north) in metres from home, and a real photo of it.
    Downloaded only if aerial*.jpg is missing: delete it and aerial*.json after changing HOME or DELIVERY."""
    points = np.array([p for s in scenes for p in s['route'] + s['flown']['pos'] + s['base']['pos']])
    middle, size = (points.max(0) + points.min(0)) / 2, np.ptp(points, axis=0) + 150      # the close-up reaches 50 m past the drone
    height = max(size[1], size[0] / 1.7)
    half = np.array([1.7 * height, height]) / 2
    box = [*(middle - half), *(middle + half)]
    path, saved = f'aerial{layers.SUF}.jpg', f'aerial{layers.SUF}.json'      # saved: the area that the photo shows
    if os.path.exists(path):
        box = json.load(open(saved))
        assert (points.min(0) - 50 >= box[:2]).all() and (points.max(0) + 50 <= box[2:]).all(), 'a flight leaves the saved photo'
    else:
        area = ','.join(f'{v + HOME[k % 2]:.1f}' for k, v in enumerate(box))
        url = ('https://wms.geo.admin.ch/?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=ch.swisstopo.swissimage-product&STYLES='
               f'&CRS=EPSG:2056&BBOX={area}&WIDTH=4000&HEIGHT={4000 / 1.7:.0f}&FORMAT=image/jpeg')
        photo = urllib.request.urlopen(url, timeout=60).read()
        assert photo[:2] == b'\xff\xd8', f'no photo came back: {photo[:200]}'
        open(path, 'wb').write(photo)
        json.dump([float(v) for v in box], open(saved, 'w'))
    return dict(box=[round(float(v), 1) for v in box], photo='data:image/jpeg;base64,' + base64.b64encode(open(path, 'rb').read()).decode())


def main():
    cases = {c['name']: c for c in fly_cases() if c['name'] in SCENES}
    i = DELIVERY
    assert all(c['verdict'][i] == 'right' for c in cases.values()), 'the demo flight must be named correctly in every situation'
    add_camera(cases, i)
    scenes = [scene(cases[k], i) for k in SCENES]
    assert not scenes[0]['steps'] and [s['steps'][-1][1][0] for s in scenes[1:]] == ['station', 'drone', 'drone', 'gps']
    for s in scenes[1:]:                       # same flight until the alarm, then hold, then home
        k = int(s['alarm'])
        assert s['flown']['pos'][:k] == s['base']['pos'][:k] and s['flown']['mode'][-1] == 2
    log, answers = [], []
    for hour, (k, s) in enumerate(zip(SCENES, scenes)):
        drone, start = 'SIM-01', datetime(2026, 12, 1, 8 + hour, tzinfo=timezone.utc)        # both invented: one drone, one flight an hour
        flown = cases[k]['flown']
        log += log_lines(cases[k]['events'][i], drone, start, flown['time'][flown['valid'][i]].max())
        answers.append(json.dumps({'device.id': drone, 'flight': start.strftime(FLIGHT), 'attacked': s['t0'] is not None,
                                   'attack_start': None if s['t0'] is None else utc(start, s['t0']), 'situation': s['title'], 'what': s['what'], 'simulated': True}))
    for name, lines in ((f'alarms{layers.SUF}.jsonl', log), (f'alarms{layers.SUF}_answers.jsonl', answers)):
        open(name, 'w', encoding='utf8', newline='\n').writelines(line + '\n' for line in lines)
    data = json.dumps(dict(scenes=scenes, causes=CAUSES, seed=layers.SEED, flight=i, **aerial(scenes))).replace('<', '\\u003c')
    page = open('dashboard_template.html', encoding='utf8').read()
    assert page.count('/*DATA*/null') == 1
    out = f'dashboard{layers.SUF}.html'
    open(out, 'w', encoding='utf8', newline='\n').write(page.replace('/*DATA*/null', data))
    print(f'{out}: flight {i}, ' + ', '.join(f"{s['title']}: alarm {s['alarm']}, ends {len(s['flown']['pos'])} s, worst off route "
          f"{max(o for o, k in zip(s['flown']['off'], s['flown']['mode']) if k < 2)} m with / {max(s['base']['off'])} m without" for s in scenes))


if __name__ == '__main__':
    main()
