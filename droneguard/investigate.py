"""Investigation step: turns one flight's alarms into a likely cause and a timeline. Rules only, no AI; it never controls the drone.

Run: python investigate.py [seed]     tests it on labelled attacks in our simulator (all SIMULATED), writes investigate*.md
"""
import json, math
from collections import Counter
from datetime import datetime, timedelta, timezone

CAUSES = {   # most serious first: the first one with evidence is the likely cause, the others are reported beside it
    'station': 'Commands carry the right signature but are wrong. The control station or its key may be in the wrong hands; an operator mistake looks the same.',
    'settings': 'The settings on the drone are not the approved ones, so it was not allowed to start. Someone changed them, or the approved copy is out of date.',
    'drone': 'Commands look right but the drone does not fly as it should. Tampered settings, a fault or unusual wind: the alarms cannot tell which.',
    'gps': 'The ground below does not match the map at the position GPS reports. GPS is being faked or has failed: the camera cannot tell which.',
    'outsider': 'Someone without the key is sending commands. They were refused.',
    'replay': 'Old commands are being sent again, or the ground and drone clocks disagree. They were refused.',
    'link': 'The link was lost: jamming, distance or a fault. On its own this is not a sign of an attack.',
}
# a refusal for any other reason means the signature was right, so it points at the control station
REFUSED = {'bad signature': 'outsider', 'not fresh': 'replay', 'replayed': 'replay'}
ALARM = {'route': 'station', 'settings': 'settings', 'flight': 'drone', 'fence': 'drone', 'camera': 'gps', 'link': 'link', 'guard': None}


def points_to(source, text):
    """The key of CAUSES that one event is evidence for; None for the guard's own actions."""
    if source != 'gate':
        return ALARM[source]
    return None if text.startswith('accepted') else REFUSED.get(text, 'station')          # an accepted `hold` alone may well be the owner's


def gate_said(text):
    return f'command {text}' if text.startswith('accepted') else f'command refused: {text}'


def investigate(events):
    """events: (time, source, text) in any order; source is 'gate' (text = see gate.note) or a key of ALARM.
    Returns (causes, timeline): keys of CAUSES, likeliest first, empty if nothing happened; and (time, text) lines."""
    seen, answers, lines = set(), {}, []
    for t, source, text in sorted(events, key=lambda e: (e[0], e[1] == 'guard', e)):        # at the same second: first the alarm, then what the guard does about it
        seen.add(points_to(source, text))
        if source == 'gate':
            answers.setdefault(text, []).append(t)
        else:
            lines.append((t, text))
    for answer, ts in answers.items():        # an attacker can send thousands: one line for each answer
        lines.append((ts[0], gate_said(answer) + (f' ({len(ts)} times, last at {ts[-1]:.0f} s)' if len(ts) > 1 else '')))
    return [c for c in CAUSES if c in seen], sorted(lines, key=lambda line: line[0])


def report(events):
    causes, lines = investigate(events)
    head = [f'Likely cause: {CAUSES[causes[0]]}'] + [f'Also seen: {CAUSES[c]}' for c in causes[1:]] if causes else ['Nothing to report.']
    return '\n'.join(head + [f'{t:6.0f} s  {text}' for t, text in lines])


LEVEL = {'gate': 'warning', 'link': 'warning', 'guard': 'info', 'commander': 'info'}      # PX4's names; every other alarm is critical
FLIGHT = '%Y-%m-%d/%H_%M_%S'                                                              # PX4 names each flight's log after its start


def utc(start, seconds):
    return (start + timedelta(seconds=float(seconds))).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def log_lines(events, drone, start, end):
    """One flight (start: a UTC datetime, end: seconds, None if it never took off) as JSON lines for a log tool. The rules in rules/ read these fields.
    Each line has what a message in a real PX4 log has, under Elastic's official names. The field must not be called `source`: Elastic keeps
    that name for network addresses and drops ours from the alert. PX4 sets its clock from GPS, so faked GPS can also fake the date;
    timestamp_us, the time since power-on, does not depend on GPS.
    An attacker can send thousands of commands and must not be able to flood the log: the gate's first answer of each kind is written at once,
    after that one line a minute. `count` is how many messages a line stands for."""
    answers, during = {}, []
    for t, source, text in sorted(events):
        if source == 'gate':
            answers.setdefault(text, []).append(t)
        else:
            during.append((t, source, text, 1))
    for text, (first, *more) in answers.items():
        during += [(first, 'gate', text, 1)] + [(min(first + 60 * (k + 1), math.inf if end is None else end), 'gate', text, n) for k, n in Counter(int((t - first) // 60) for t in more).items()]
    during.sort(key=lambda e: (e[0], e[1] == 'guard'))         # at the same second: first the alarm, then what the guard does about it
    whole = during if end is None else [(0, 'commander', 'Takeoff detected', 1), *during, (end, 'commander', 'Landing detected', 1)]
    return [json.dumps({'@timestamp': utc(start, t), 'timestamp_us': round(float(t) * 1e6), 'device.id': drone, 'flight': start.strftime(FLIGHT),
                        'log.level': 'info' if source == 'gate' and text.startswith('accepted') else LEVEL.get(source, 'critical'), 'event.provider': source,
                        'message': gate_said(text) if source == 'gate' else text.removeprefix(f'{source}: '), 'count': n, 'simulated': True})
            for t, source, text, n in whole]


def selftest():
    first = lambda *ev: investigate(ev)[0]
    assert first() == [] and report([]) == 'Nothing to report.'
    assert first((5, 'gate', 'bad signature')) == ['outsider'] and first((5, 'gate', 'replayed')) == first((5, 'gate', 'not fresh')) == ['replay']
    assert first((5, 'gate', 'not allowed')) == first((5, 'gate', 'malformed')) == first((5, 'gate', 'out of order')) == first((5, 'route', 'x')) == ['station']
    assert first((5, 'flight', 'x')) == first((5, 'fence', 'x')) == ['drone'] and first((5, 'link', 'x')) == ['link'] and first((5, 'settings', 'x')) == ['settings']
    assert [json.loads(x)['log.level'] for x in log_lines([(5, 'settings', 'x')], 'SIM-01', datetime(2026, 1, 1, tzinfo=timezone.utc), None)] == ['critical']      # it never took off, so the log must not say so
    assert first((5, 'link', 'x'), (9, 'camera', 'x')) == ['gps', 'link']
    assert first((5, 'guard', 'holds')) == first((5, 'gate', 'accepted: hold')) == []                                                       # its own actions are not evidence
    # noise from outside must not hide the serious alarm, whatever the order
    ev = [(1, 'gate', 'bad signature'), (3, 'gate', 'bad signature'), (4, 'link', 'link lost'), (9, 'flight', 'x'), (9, 'guard', 'holds')]
    assert investigate(ev) == investigate(ev[::-1])
    causes, lines = investigate(ev)
    assert causes == ['drone', 'outsider', 'link']
    assert lines == [(1, 'command refused: bad signature (2 times, last at 3 s)'), (4, 'link lost'), (9, 'x'), (9, 'holds')]
    assert first((20, 'route', 'x'), (9, 'flight', 'x')) == ['station', 'drone']


def checks(stack):
    """The guard's checks as (source, (score, limit), text of the alarm). stack: layers.build()'s full protection."""
    fence, route, flight = stack
    return (('route', route, 'accepted command leads off the approved route'), ('flight', flight, 'more than 5 m off the approved route'),
            ('fence', fence, 'outside the geofence'))


def fly_guarded(m, atk, seed, sources, extra):
    """Flies missions m without and with the guard. extra(i): more events of flight i, such as refused commands.
    Returns both flights and, for each mission, the time of the first alarm, the events and when the flight was over."""
    import numpy as np
    import layers
    from sim import HOLD_S
    base = layers.fly(m, atk, seed)
    times = [layers.first_alarm(base, [layer]) for _, layer, _ in sources]
    ta = np.min(times, 0)                                   # the guard takes over at the first alarm, as in layers.py
    flown = layers.fly(m, atk, seed, ta)
    events, ends = [], []
    for i in range(len(ta)):
        end = flown['time'][flown['valid'][i]].max()
        if np.isfinite(ta[i]):
            end = max(end, ta[i] + HOLD_S)                  # near home it has arrived as soon as it stops holding
        ev = [x for x in extra(i) if x[0] <= end]
        ev += [(t[i], source, text) for t, (source, _, text) in zip(times, sources) if np.isfinite(t[i]) and t[i] == ta[i]]
        if np.isfinite(ta[i]):
            ev += [(ta[i], 'guard', 'guard: holds position'), (ta[i] + HOLD_S, 'guard', 'guard: flies home')]
            ev += [(end, 'guard', 'guard: arrived home')] if not flown['valid'][i, -1] else []
        events.append(ev)
        ends.append(float(end))
    return base, flown, ta, events, ends


def fly_cases():
    """Flies each labelled attack without and with the guard. Yields one dict per case; events and verdict have one entry per flight.
    verdict: did the investigation name the 'right' cause, a 'wrong' one or 'nothing'; None = the flight was over before the attack."""
    import numpy as np
    import gate, layers
    from sim import no_attack
    m, stacks, attacks = layers.build()
    sources = checks(stacks[layers.FULL])
    shift, hidden, wind = attacks.values()                      # the same attacks as in layers.md
    t0, sim_seed, n = shift['t0'], layers.SEED + 1000, len(shift['t0'])
    none = no_attack(n)
    normal = layers.fly(m, none, sim_seed)
    noise = {k: gate.fly(m, a, k, True, sim_seed)[2] for k, a in (('no key', shift), ('replay', dict(none, t0=t0)))}
    key = bytes(32)
    forbidden = gate.Gate(key).check(gate.sign(key, 0.0, 'set_param', -0.6), 0.0)[1]
    as_gate = lambda L: [(t, 'gate', reason) for t, reason in L]
    cut = lambda i: (t0[i] + layers.LINK_CUT, 'link', 'link lost')
    # name: (attack flown, extra events of flight i, right cause). The gate makes refused packets harmless (gate.md), so those flights are the plain ones.
    cases = {
        'No attack': (none, lambda i: [], None),
        'Has the key: shifts the route': (shift, lambda i: [], 'station'),
        'Has the key: sends a forbidden command': (none, lambda i: [(t0[i], 'gate', forbidden)], 'station'),
        'Drone drifts, commands look right': (hidden, lambda i: [], 'drone'),
        'Wind compensation tampered with': (wind, lambda i: [], 'drone'),
        'No key: forged commands': (none, lambda i: as_gate(noise['no key'][i]), 'outsider'),
        'Old commands replayed': (none, lambda i: as_gate(noise['replay'][i]), 'replay'),
        'Link lost, no attack': (none, lambda i: [cut(i)], 'link'),
        'Drone drifts behind forged commands, link cut after 10 s': (
            hidden, lambda i: as_gate(x for x in noise['no key'][i] if x[0] < cut(i)[0]) + [cut(i)], 'drone'),
    }
    over = np.array([normal['time'][v].max() for v in normal['valid']]) < t0
    for name, (atk, extra, right) in cases.items():
        base, flown, ta, events, _ = fly_guarded(m, atk, sim_seed, sources, extra)
        verdict = []
        for i, ev in enumerate(events):
            causes, _ = investigate(ev)
            early = right is not None and ta[i] < t0[i]
            got = causes[0] if causes else None
            verdict.append(None if right is not None and over[i] else 'right' if got == right and not early else 'nothing' if got is None else 'wrong')
        yield dict(name=name, attacked=right is not None, base=base, flown=flown, t0=t0, ta=ta, events=events, verdict=verdict, sources=sources)


def main():
    import layers
    selftest()
    rows, examples = [], []
    for c in fly_cases():
        v, delay = c['verdict'], c['ta'] - c['t0']
        early = sum(c['attacked'] and x is not None and d < 0 for x, d in zip(v, delay))
        rows.append(f'| {c["name"]} | {v.count("right")} | {v.count("wrong")} | {early} | {v.count("nothing")} |')
        if c['name'].startswith(('Has the key: shifts', 'Drone drifts behind')):
            good = sorted((i for i, x in enumerate(v) if x == 'right'), key=lambda i: delay[i])
            examples.append((c['name'], c['events'][good[len(good) // 2]]))     # the flight with the middle delay
    L = [f'# Investigation step: does it name the right cause? (SIMULATED, seed {layers.SEED}, {len(v)} flights)', '',
         'An alarm before the attack starts counts as a wrong cause, even if the name happens to fit.',
         f'Left out of every attack row: {v.count(None)} flights that were over before the attack starts (the simulator jumps ahead where a route crosses itself).', '',
         '| What happened | Right cause | Wrong cause | Of these, false alarm before the attack | Nothing named |', '|---|---|---|---|---|', *rows]
    L += ['', 'The rows with refused commands or a lost link are nearly right by construction: the gate states the reason. The real test is the rows',
          'where the drone drifts or the wind compensation is tampered with, and whether noise hides a serious alarm.', '',
          'The link cut is only an entry in the log here; the simulated drone keeps flying the mission it has on board.']
    for name, ev in examples:
        L += ['', f'## Example: {name}', '', '```', report(ev), '```']
    open(f'investigate{layers.SUF}.md', 'w', encoding='utf8').write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
