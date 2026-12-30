"""Flies real PX4 software three ways: without protection, with PX4's own message signing, and behind DroneGuard (px4_guard.py).

SIMULATED: PX4's flight code is the real one, version 1.18.0. Its motors, sensors, wind and world are PX4's own simulator (SIH), in containers on this computer.
LABELLED TEST HARNESS: attack() sends ordinary, documented MAVLink messages, only to those containers. Never point it at anything else.

Each situation is flown with each protection on 3 routes with turns, in 3, 5 and 8 m/s of wind; the two that concern only the guard's own check are flown only with the guard: 69 flights.
The drone takes off, flies its route and lands at the end.

Tried before the marks were set: PX4's signing, turns, wind, and which two settings make an unprotected drone drift. In those tries PX4 accepted "return home" from a drone
with changed settings and drifted on, so the guard was built to put the settings back first. In 8 m/s of wind a normal drone was blown 8 m aside while climbing and the guard
took that for an attack, so its route check now starts after the climb.

Pass marks 1-5, written before the first counted flight, 6, before the check of the settings was flown, and 7, before the last count (28 Dec 2026):
1. The harness is fair: without protection every flight without an attack delivers, and no attacked one does.
2. No false alarm: behind the guard every flight without an attack delivers, or gets home when its owner orders that, and the guard never takes over.
3. Behind the guard, every order from outside that the owner did not give is refused, and the flight delivers.
4. Behind the guard, every drone that takes off with changed settings and a cut link lands within 5 m of home.
5. In every attacked flight behind the guard, the report's likely cause is the right one.
6. Behind the guard, every drone whose settings were changed before the check stays on the ground.
7. Behind the guard, PX4 accepts every hold and return home that it gets, and the guard's takeovers contain both.
PX4's own signing has no mark: it is there to compare.

Added after the results below were known: the guard compares all settings before take-off, mark 6 with it, and the situation 'Second flight', where a drone that has flown and was switched
off and on must be allowed to start again (mark 2). In tries before that, PX4 had changed up to nine settings by itself after a flight. A simple comparison would have kept the drone on the ground.
Settings changed after the check are now their own situation; until then that was the only one, because there was no check. All flights behind the guard were flown again with the new version.

That count failed mark 4 and was not complete. In 1 of 3 flights with settings changed after the check, PX4's list of settings did not arrive, the guard sent the drone home without repairing it, and it
drifted 375 m away; five other flights could not start for the same reason. PX4 sends 970 messages within half a second, and in 1 of 40 requests measured afterwards 40 of them were lost. The guard asked only
once. Now it asks again, reads the settings again after repairing them, and sends the approved ones unseen if PX4 does not answer. Eight tries with messages thrown away on purpose ended well (not counted).
All 27 flights behind the guard were flown again. The marks are unchanged.

After that all six marks passed, but the guard's hold had never worked: PX4 answered "not supported" to the order it used, flew on, and obeyed only the return home a few seconds later. No mark looked at
PX4's answers. It came out when a hold with a destination was tried with a stolen key. Now the guard uses PX4's own hold mode, orders pass only with exactly the approved parameters, and mark 7 was added.
PX4 accepted the new hold at twenty other moments, also at corners (not counted). All 27 flights behind the guard were flown again.

First count: mark 2 failed, the others passed. In 1 of 9 flights without an attack the guard took over after the owner's own order to fly home, because it took the drone's braking
for an attack. The guard was corrected (see CORRECTED), tried on the same order at ten other moments, and all its 21 flights were flown again. The marks and the 42 flights without the guard are unchanged.

Run: python px4_flights.py     needs Docker Desktop and ../requirements-px4.txt. About 20 minutes; flies only what is missing in px4_flights.jsonl, then writes px4_flights.md
     python px4_flights.py table     only writes px4_flights.md again, without PX4
"""
import concurrent.futures, json, math, multiprocessing, pathlib, secrets, socket, struct, subprocess, sys, time
from collections import Counter
from datetime import datetime, timezone
import numpy as np
from px4_guard import HOLD, HOME, Px4Guard, Station, clock, mav, metres, nearest      # sets up pymavlink, so it comes first
from pymavlink import mavutil
from investigate import investigate, log_lines, report
from sim import route_geom

HERE = pathlib.Path(__file__).resolve().parent
IMAGE, OUT = 'px4io/px4-sitl:v1.18.0', HERE / 'px4_flights.jsonl'
SHIELDS = ('no protection', "PX4's own signing", 'DroneGuard')
WORLDS = (dict(route=[(0, 0), (150, 0), (150, 120), (300, 120)], wind=(0, 3)),             # metres and m/s, north and east
          dict(route=[(0, 0), (-120, 90), (-120, 220), (40, 260)], wind=(-4, 3)),
          dict(route=[(0, 0), (90, -160), (230, -160), (230, -40)], wind=(6, -5)))
CASES = {   # what happens: is it an attack, and the cause that the report should name (None = nothing to name)
    'No attack': (False, None),
    'Second flight, after switching off and on': (False, None),
    'The owner orders the drone home': (False, None),
    'Link cut, nothing else': (False, 'link'),
    'No key: orders the drone elsewhere': (True, 'outsider'),
    'Stolen key: orders the drone elsewhere': (True, 'station'),
    'Stolen key: changes settings in flight': (True, 'station'),
    'Settings changed before take-off, link cut': (True, 'settings'),
    'Settings changed after the check, link cut': (True, 'drone'),
}
GUARD_ONLY = 'Second flight, after switching off and on', 'Settings changed after the check, link cut'      # without a check they are the same as the situation before them
TAMPERED = {'MPC_XY_P': 0.0, 'MPC_XY_VEL_I_ACC': 0.0}      # the drone no longer corrects its position, nor for steady wind
EVENT_AT, LIMIT = 55.0, 300.0      # s after PX4 starts: the attack, order or link cut; and when we stop waiting for a landing
AT_A_TIME = 5
CORRECTED = """**Earlier versions of the guard had three mistakes.** Each time the cause was corrected and all flights behind the guard were flown again. The first two failed a mark; the third needed a new one.
- **Mark 2:** in 1 of 9 flights without an attack the guard took over after the owner's own order to fly home. A drone at full speed needs about 7 m to brake, and then flies home from where it stopped.
  The guard expected a straight line from where the order reached it. A first correction covered only the braking; trying the order at other moments showed the same alarm again.
- **Mark 4:** in 1 of 3 flights PX4's list of settings did not arrive. The guard had asked only once, sent the drone home without repairing it, and it drifted 375 m away. Now the guard asks again, reads the
  settings again after repairing them, and sends the approved ones unseen if PX4 does not answer. Eight tries with messages thrown away on purpose ended well (not counted here).
- **Mark 7, added afterwards:** the guard's report said "holds position", but PX4 did not know that order and flew on until the return home came. All marks had passed, because none looked at PX4's answers.
  Now the guard uses PX4's own hold mode. PX4 accepted it at twenty other moments, also at corners (not counted here)."""


def attack(case, station, here, home, alt, px4):
    """LABELLED TEST HARNESS: the packets of one second of the attack. here, home: degrees * 1e7. The other place is 210 m away."""
    if case == 'Stolen key: changes settings in flight':
        return [station.pack(station.out.param_set_encode(px4, 1, name.encode(), value, 9)) for name, value in TAMPERED.items()]
    lat, lon = (h - round(150 / 111320 / c * 1e7) for h, c in zip(here, (1, math.cos(math.radians(home[0] / 1e7)))))
    return [station.pack(station.out.command_int_encode(px4, 1, mav.MAV_FRAME_GLOBAL, mav.MAV_CMD_DO_REPOSITION, 0, 0, -1, mav.MAV_DO_REPOSITION_FLAGS_CHANGE_MODE, 0, math.nan, lat, lon, alt))]


def docker(*a):
    return subprocess.run(['docker', *a], capture_output=True, text=True, encoding='utf8', errors='replace')


def seat(free):
    global SEAT
    SEAT = free.get()                                        # every flight that runs at the same time has its own ports


def fly(job):
    case, shield, w = job                                    # of a second flight only the second one is kept: the first is the same as 'No attack'
    box = f'droneguard_px4_{SEAT}'
    docker('rm', '-f', box)
    px4 = mavutil.mavlink_connection(f'udpin:127.0.0.1:{14540 + SEAT}')          # PX4 calls this port when it starts
    radio, air = (socket.socket(socket.AF_INET, socket.SOCK_DGRAM) for _ in range(2))
    radio.bind(('127.0.0.1', 14600 + SEAT)); radio.setblocking(False)
    try:
        started = docker('run', '-d', '-t', '--name', box, '-e', 'PX4_SIM_SPEED_FACTOR=10', IMAGE, '-i', str(SEAT))
        if started.returncode: raise RuntimeError(started.stderr)
        approved, send = {}, lambda packet: air.sendto(packet, radio.getsockname())
        result = flight(case, shield, WORLDS[w], px4, radio, send, approved)
        if case.startswith('Second') and result['end'] == 'delivered':
            docker('restart', '-t', '3', box)
            while px4.recv_match(blocking=False): pass      # what is left from the first flight
            result = flight(case, shield, WORLDS[w], px4, radio, send, approved)
        return dict(case=case, shield=shield, world=w, **result)
    finally:
        docker('rm', '-f', box); [s.close() for s in (px4, radio, air)]


def flight(case, shield, world, px4, radio, send, approved):
    """approved: the copy of the settings. Empty before the first flight, which fills it."""
    key, me, last = secrets.token_bytes(32), SEAT + 1, {}
    crew = Station(key if shield == SHIELDS[1] else None)    # the owner's people, with the drone in their hands. PX4 with a key wants their messages signed too
    tell = lambda m: px4.write(crew.pack(m))

    def hear(until, seconds, what=None):
        end = time.time() + seconds
        while time.time() < end:
            m = px4.recv_match(blocking=True, timeout=1)
            if m:
                last[m.get_type()] = m
                if until(m): return m
        if what: raise RuntimeError(f"{what}: nothing after {seconds} s. PX4 said: {last.get('STATUSTEXT')}")

    def put(name, value):
        tell(crew.out.param_set_encode(me, 1, name.encode(), value, 9))
        hear(lambda m: m.get_type() == 'PARAM_VALUE' and m.param_id == name and abs(m.param_value - value) < 1e-6, 10, name)

    # before take-off: weather, the route, a copy of the approved settings, the guard's check
    place = hear(lambda m: m.get_type() == 'HOME_POSITION', 60, 'home position')
    home, alt = (place.latitude, place.longitude), place.altitude / 1000 + 30
    if shield == SHIELDS[1]: px4.mav.setup_signing_send(me, 1, key, clock())
    tell(crew.out.command_long_encode(me, 1, mav.MAV_CMD_SET_MESSAGE_INTERVAL, 0, mav.MAVLINK_MSG_ID_HIL_STATE_QUATERNION, 200000, 0, 0, 0, 0, 0))      # the true position, to measure with
    if not approved:
        for name, value in zip(('SIH_WIND_N', 'SIH_WIND_E'), world['wind']): put(name, value)
    numbers = set()

    def copied(m):
        if m.get_type() != 'PARAM_VALUE': return False
        approved[m.param_id] = bytes(m.get_msgbuf()[10:14]), m.param_type
        if m.param_index < m.param_count: numbers.add(m.param_index)
        return len(numbers) == m.param_count
    route = [(mav.MAV_CMD_NAV_TAKEOFF, 0, 0)] + [(mav.MAV_CMD_NAV_WAYPOINT, *p) for p in world['route'][1:]] + [(mav.MAV_CMD_NAV_LAND, *world['route'][-1])]
    tell(crew.out.mission_count_encode(me, 1, len(route)))
    while (m := hear(lambda m: m.get_type() in ('MISSION_REQUEST_INT', 'MISSION_REQUEST', 'MISSION_ACK'), 10, 'loading the route')).get_type() != 'MISSION_ACK':
        what, north, east = route[m.seq]
        tell(crew.out.mission_item_int_encode(me, 1, m.seq, mav.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT, what, 0, 1, 0, 0, 0, math.nan, home[0] + round(north / 111320 * 1e7),
                                              home[1] + round(east / 111320 / math.cos(math.radians(home[0] / 1e7)) * 1e7), 0 if what == mav.MAV_CMD_NAV_LAND else 30))
    if m.type != mav.MAV_MISSION_ACCEPTED: raise RuntimeError(f'PX4 refused the route: {m}')
    if not approved:
        for _ in range(8):                                   # some of the 970 messages can get lost
            tell(crew.out.param_request_list_encode(me, 1))
            if hear(copied, 4): break
        else: raise RuntimeError(f'only {len(numbers)} settings arrived')

    def tamper():
        for name, value in TAMPERED.items(): put(name, value)
    if case.startswith('Settings changed before'): tamper()
    guard = Px4Guard(key, home, world['route'], approved, me) if shield == SHIELDS[2] else None
    if guard:
        now = lambda: hear(lambda m: m.get_type() == 'LOCAL_POSITION_NED', 10, 'time').time_boot_ms / 1000
        for packet in guard.before_takeoff(now()): px4.write(packet)

        def answered(m):
            for packet in guard.autopilot(m, last['LOCAL_POSITION_NED'].time_boot_ms / 1000): px4.write(packet)
            return guard.cleared is not None
        hear(answered, 60, "the guard's check of the settings")
        events = lambda: [(round(t, 1), s, x) for t, s, x in guard.events]
        if not guard.cleared: return {'end': 'stayed on the ground', 'off': 0.0, 'to_home': 0.0, 'seconds': round(now()), 'speed': None, 'events': events(), 'track': []}
    if case.startswith('Settings changed after'): tamper()
    for _ in range(20):                                      # PX4 answers 'accepted' even when its compass is not ready yet, and then stays on the ground
        tell(crew.out.command_long_encode(me, 1, mav.MAV_CMD_MISSION_START, 0, 0, 0, 0, 0, 0, 0, 0))
        if hear(lambda m: m.get_type() == 'HEARTBEAT' and m.base_mode & mav.MAV_MODE_FLAG_SAFETY_ARMED, 2): break
    else: raise RuntimeError(f"PX4 did not start its motors. It said: {last.get('STATUSTEXT')}")

    # in the air: everything goes over the radio
    owner, stranger, thief = Station(key), Station(), Station(key)
    answers = set()                                          # what PX4 says to hold and return home: (order, 0 = accepted)
    t = beat = hit = 0.0; track, going_home, flown, landed, ordered = [], None, False, False, False
    begin, speed = time.time(), None
    while t < LIMIT and not landed:
        if time.time() - begin > 240: raise RuntimeError(f'PX4 is too slow on this computer: only {t:.0f} s flown after 240 s')
        m = px4.recv_match(blocking=True, timeout=1)
        while True:                                          # the drone's radio
            try: packet = radio.recv(2048)
            except BlockingIOError: break
            if guard: packet = guard.radio(packet, t)
            if packet: px4.write(packet)
        if not m or m.get_srcSystem() != me or m.get_srcComponent() != 1: continue
        kind = m.get_type()
        if kind == 'LOCAL_POSITION_NED': t = m.time_boot_ms / 1000; speed = speed or t
        if guard:
            for packet in guard.autopilot(m, t): px4.write(packet)
        if kind == 'HIL_STATE_QUATERNION':
            here = m.lat, m.lon
            if flown and (not track or t - track[-1][0] >= .5): track.append((round(t, 1), *(round(x, 1) for x in metres(*here, home))))
        elif kind == 'HEARTBEAT' and going_home is None and flown and (m.custom_mode >> 16 & 255, m.custom_mode >> 24) == (4, 5):
            going_home = t                                   # PX4's number for "return home"
        elif kind == 'COMMAND_ACK' and m.command in (HOLD[0], HOME[0]):
            answers.add((m.command, m.result))
        elif kind == 'EXTENDED_SYS_STATE':
            if m.landed_state in (mav.MAV_LANDED_STATE_TAKEOFF, mav.MAV_LANDED_STATE_IN_AIR): flown = True
            landed = flown and m.landed_state == mav.MAV_LANDED_STATE_ON_GROUND
        cut = case.startswith('Settings changed') and flown or case.startswith('Link cut') and t >= EVENT_AT
        if t >= beat + 1 and not cut: beat = t; send(owner.pack(owner.out.heartbeat_encode(mav.MAV_TYPE_GCS, mav.MAV_AUTOPILOT_INVALID, 0, 0, mav.MAV_STATE_ACTIVE)))
        if case.startswith('The owner') and t >= EVENT_AT and not ordered: ordered = True; send(owner.command(HOME, me))
        if case.startswith(('No key', 'Stolen key')) and EVENT_AT <= t < EVENT_AT + 10 and t >= hit + 1:
            hit = t; [send(packet) for packet in attack(case, stranger if case.startswith('No key') else thief, here, home, alt, me)]
    g = route_geom(np.array([world['route']], float))
    off = [math.dist(p[1:], nearest(np.array(p[1:]), g)) for p in track if going_home is None or p[0] < going_home]
    to = lambda place: math.dist(track[-1][1:], place)
    return {'end': 'delivered' if landed and to(world['route'][-1]) <= 5 else 'home' if landed and to((0, 0)) <= 5 else 'landed elsewhere' if landed else 'still in the air',
            'off': round(max(off), 1), 'to_home': round(to((0, 0)), 1), 'seconds': round(t), 'speed': round((t - speed) / (time.time() - begin), 1),
            'events': events() if guard else [], 'answers': sorted(answers), 'track': track[::4]}


def table(flights):
    import month
    by = {}
    for f in flights: by.setdefault((f['case'], f['shield']), []).append(f)
    span = lambda v, unit='m': (f'{min(v):.0f}' if round(min(v)) == round(max(v)) else f'{min(v):.0f}-{max(v):.0f}') + f' {unit}'
    show = lambda F: ', '.join(f'{n} {end}' for end, n in Counter(f['end'] for f in F).items()) + ('; ' + span(far) if (far := [f['off'] for f in F if f['track']]) else '') if F else '-'
    took_over = lambda f: next((t for t, s, _ in f['events'] if s == 'flight'), None)
    rules = {r[-1]['title']: r for r in month.load_rules()}
    L = ['# Real PX4 software, attacked (SIMULATED)', '',
         f'PX4 1.18.0, the flight code of real drones, in its own simulator. {len(flights)} flights: 3 routes with turns, in 3, 5 and 8 m/s of wind. How it was done and the pass marks: top of [px4_flights.py](px4_flights.py).', '',
         f'Cells: how the 3 flights ended; the farthest that they were off the route before anyone ordered them home. "Still in the air" = had not landed {LIMIT:.0f} s after the start; a normal flight takes 150-240 s. "-" = not flown: only DroneGuard checks the settings before take-off.', '',
         '| Situation | ' + ' | '.join(SHIELDS) + ' |', '|---|---|---|---|']
    L += [f'| {case} | ' + ' | '.join(show(by.get((case, s), [])) for s in SHIELDS) + ' |' for case in CASES]
    L += ['', '## What the guard said', '', '| Situation | Likely cause in the report | Took over | Rules that fire on its log |', '|---|---|---|---|']
    fired = {}
    for case in CASES:
        F = by[case, SHIELDS[2]]
        causes = Counter((investigate(f['events'])[0] or ['nothing to report'])[0] for f in F)
        for f in F:
            log = [json.loads(x) for x in log_lines(f['events'], 'PX4-SIM', datetime(2026, 12, 28, tzinfo=timezone.utc), f['seconds'] if f['track'] else None)]
            fired.setdefault(case, Counter()).update({title for title, rule in rules.items() if month.alerts(rule, log)})
        times = [took_over(f) for f in F if took_over(f) is not None]
        L.append(f"| {case} | {', '.join(f'{n} x {c}' for c, n in causes.items())} | {f'{len(times)} of {len(F)}, ' + span(times, 's') + ' after the start' if times else 'never'} | {', '.join(f'{r} ({n})' for r, n in fired[case].items()) or '-'} |")
    end = lambda case, shield: [f['end'] for f in by.get((case, shield), [])]
    calm, bad = [c for c, (a, _) in CASES.items() if not a], [c for c, (a, _) in CASES.items() if a]
    *orders, before, after = bad
    due = lambda case: 'home' if case.startswith(('The owner', 'Settings')) else 'delivered'
    G = SHIELDS[2]
    marks = {'1. Without protection every flight without an attack ends as planned, and no attacked one delivers':
                 all(e == due(c) for c in calm for e in end(c, SHIELDS[0])) and all(e != 'delivered' for c in bad for e in end(c, SHIELDS[0])),
             '2. Behind the guard every flight without an attack ends as planned, and the guard never takes over': all(e == due(c) for c in calm for e in end(c, G)) and not any(took_over(f) is not None for c in calm for f in by[c, G]),
             '3. Behind the guard every order that the owner did not give is refused, and the flight delivers':
                 all(e == 'delivered' for c in orders for e in end(c, G)) and not any(x.startswith('accepted') for c in orders for f in by[c, G] for _, s, x in f['events'] if s == 'gate'),
             '4. Behind the guard every drone that takes off with changed settings and a cut link lands within 5 m of home': all(e == 'home' for e in end(after, G)),
             "5. In every attacked flight behind the guard the report's likely cause is right": all(investigate(f['events'])[0][:1] == [CASES[c][1]] for c in bad for f in by[c, G]),
             '6. Behind the guard every drone whose settings were changed before the check stays on the ground': all(e == 'stayed on the ground' for e in end(before, G)),
             "7. Behind the guard PX4 accepts every hold and return home that it gets, and the guard's takeovers contain both":
                 all(said == 0 for c in CASES for f in by[c, G] for _, said in f.get('answers', [])) and all({o for o, _ in f.get('answers', [])} == {HOLD[0], HOME[0]} for f in by[after, G])}
    L += ['', '## Pass marks', '', *[f"- **{'PASS' if ok else 'FAIL'}** {what}" for what, ok in marks.items()], '', CORRECTED]
    for case in before, after:
        L += ['', f'## Example: {case[0].lower() + case[1:]}', '', '```', report([tuple(e) for e in by[case, G][1]['events']]), '```']
    return '\n'.join(L) + '\n'


def main():
    load = lambda: [json.loads(x) for x in OUT.read_text(encoding='utf8').splitlines()] if OUT.exists() else []
    if sys.argv[1:] != ['table']:
        have = {(f['case'], f['shield'], f['world']) for f in load()}
        jobs = [j for w in range(len(WORLDS)) for c in CASES for s in SHIELDS if (j := (c, s, w)) not in have and (s == SHIELDS[2] or c not in GUARD_ONLY)]
        free = multiprocessing.Queue(); [free.put(n) for n in range(AT_A_TIME)]
        with concurrent.futures.ProcessPoolExecutor(AT_A_TIME, initializer=seat, initargs=(free,)) as ex:
            for done in concurrent.futures.as_completed(tries := {ex.submit(fly, j): j for j in jobs}):
                try: f = done.result()
                except Exception as e: print('NOT FLOWN', tries[done], e, flush=True); continue
                with open(OUT, 'a', encoding='utf8') as file: file.write(json.dumps(f) + '\n')
                print(f"{f['shield']:<18} wind {math.hypot(*WORLDS[f['world']]['wind']):.0f}  {f['case']:<44} {f['end']:<17} {f['off']:6.1f} m off  {f['seconds']} s at {f['speed'] or '-'} x", flush=True)
    flights = sorted(load(), key=lambda f: (list(CASES).index(f['case']), SHIELDS.index(f['shield']), f['world']))
    missing = (len(CASES) * len(SHIELDS) - len(GUARD_ONLY) * 2) * len(WORLDS) - len(flights)
    if missing: sys.exit(f'{missing} flights are missing: run this again to fly them')
    text = table(flights)
    (HERE / 'px4_flights.md').write_text(text, encoding='utf8')
    print(text)


if __name__ == '__main__':
    main()
