"""A month of drone flights as one log, and what the rules in rules/ find in it. All flights SIMULATED.

Run: python month.py     (about a minute) writes month.jsonl, month_answers.jsonl and month.md

The setup was written down before the first run (27 Dec 2026). The numbers of flights, attacks and mistakes are made up:
nobody has published how often these happen. One random seed, one run; the checks and their limits are the ones from layers.py, not tuned for this.
- November 2026, five drones, 1,020 flights at random times between 07:00 and 19:00 UTC.
- 20 attacked flights: 3 stolen key that shifts the route, 2 stolen key with a forbidden command, 3 hidden drift, 3 tampered wind correction,
  3 forged commands, 3 replayed commands, 3 link cut and then faked GPS.
- 1,000 flights without an attack. In 60 of them something harmless happens that can look like one: 50 lose the link, 4 start with the wrong key in the control
  station and 4 with a wrong clock (each put right after 30 s), 2 operators send a forbidden command by mistake. In 2 more the GPS receiver fails.
- The faked and failed GPS flights are not flown again: each is a random flight with its alarm times from the finished camera test (../data/camera/test, AI,
  GPS sliding 1 m/s for faked and 0.5 m/s for failed), out of those that landed. They can include flights that the camera missed.
- In that test the camera raised no false alarm on 96 normal flights, so it raises none on the other flights here. The true rate could be up to about 3%.
An alert is right if the flight was attacked and the attack had started. Every other alert is false, whatever caused it.

This is the third version of the month, with the same setup and the same random seed each time:
1. 192 alerts, 38 right and 154 false. Some camera alarms were missing, and a few logs did not begin with the takeoff or end with the landing.
2. 210 alerts, 41 right and 169 false. 134 of the false ones came from the drift check, then a learned model with a limit that allowed about 10%. Looking for the
   reasons also showed that the simulated autopilot was far worse than a real one (see autopilot.md) and that one bad second at takeoff was enough for an alarm.
3. The numbers in month.md: autopilot fixed, camera test repeated, and the drift check is now a plain limit, 5 m off the route.
"""
import json, pathlib
from collections import Counter
from datetime import datetime, timedelta, timezone

HERE = pathlib.Path(__file__).resolve().parent
DRONES, DAYS, NORMAL, SEED = 5, 30, 1000, 20261101


def hits(rule, event):
    """shortcut: understands only what our rules use, one `selection` (a map, or a list of maps joined by OR); use a real Sigma tool for more."""
    assert rule['detection']['condition'] == 'selection'
    maps = rule['detection']['selection']
    return any(all(event[k] in (v if isinstance(v, list) else [v]) for k, v in m.items()) for m in (maps if isinstance(maps, list) else [maps]))


def alerts(rule, log):
    """The log lines on which a rule raises an alert. rule: the documents of one file; the last one may link two others: first A, then B, in the same group.
    log must be sorted by time."""
    *parts, last = rule
    if 'correlation' not in last:
        return [e for e in log if hits(last, e)]
    c = last['correlation']
    assert c['type'] == 'temporal_ordered' and len(c['rules']) == 2 and c['timespan'].endswith('m')
    first, second = (next(p for p in parts if p['name'] == name) for name in c['rules'])
    span, seen, out = timedelta(minutes=int(c['timespan'][:-1])), {}, []
    for e in log:
        group, now = tuple(e[k] for k in c['group-by']), datetime.fromisoformat(e['@timestamp'])
        if hits(first, e):
            seen[group] = now
        elif hits(second, e) and group in seen and now - seen.pop(group) <= span:
            out.append(e)
    return out


def load(name):
    return [json.loads(line) for line in (HERE / name).read_text(encoding='utf8').splitlines()]


def load_rules():
    import yaml
    return [list(yaml.safe_load_all(f.read_text(encoding='utf8'))) for f in sorted((HERE / 'rules').glob('*.yml'))]


def report(log, answers):
    key = lambda e: (e['device.id'], e['flight'])
    truth = {key(a): a for a in answers}
    right = lambda e: truth[key(e)]['attacked'] and e['@timestamp'] >= truth[key(e)]['attack_start']
    found, origin, rows = set(), Counter(), []
    for rule in load_rules():
        a = alerts(rule, log)
        good = [e for e in a if right(e)]
        found |= {key(e) for e in good}
        for k, ok in {(key(e), right(e)) for e in a}:
            origin[ok, truth[k]['situation'], rule[-1]['title']] += 1
        rows.append((rule[-1]['title'], rule[-1]['level'], len(a), len(good), len(a) - len(good), len({key(e) for e in a})))
    flown = Counter(a['situation'] for a in answers if a['attacked'])
    caught = Counter(truth[k]['situation'] for k in found)
    total = [sum(r[k] for r in rows) for k in (2, 3, 4)]
    L = ['# A month of flights: what do the rules find? (SIMULATED)', '',
         f'{len(answers):,} flights, {sum(flown.values())} of them attacked, {len(log):,} log lines. How the month was made, and what is invented in it: top of [month.py](month.py).', '',
         f'**{total[0]} alerts: {total[1]} right, {total[2]} false. {sum(caught.values())} of {sum(flown.values())} attacks raised at least one right alert.**', '',
         '| Rule | Level | Alerts | Right | False | Flights |', '|---|---|---|---|---|---|', *('| ' + ' | '.join(map(str, r)) + ' |' for r in rows), '',
         '| Attack | Flights | With a right alert |', '|---|---|---|', *(f'| {s} | {n} | {caught[s]} |' for s, n in flown.items()), '',
         'An alert counts as right when the flight was under attack at that moment, even if the rule names the wrong cause. This table shows where each one came from:', '',
         '| | What happened on the flight | Rule | Flights |', '|---|---|---|---|',
         *(f"| {'right' if ok else 'false'} | {s} | {r} | {n} |" for (ok, s, r), n in sorted(origin.items(), key=lambda x: (-x[0][0], -x[1], x[0])))]
    return '\n'.join(L) + '\n'


FLIES_HOME, GPS_WRONG, DRIFTS = 'guard: flies home by camera, not by GPS', 'the ground does not fit the GPS position', 'more than 5 m off the approved route'


def fly_month():
    """Yields one dict per flight: situation, what, attacked, t0 (s), events, end (s)."""
    import numpy as np
    import gate, layers
    from investigate import checks, fly_guarded
    from sim import HOLD_S, gen_missions, make_attack, no_attack
    _, stacks, _ = layers.build()
    sources, rng = checks(stacks[layers.FULL]), np.random.default_rng(SEED)
    tested = [y for f in sorted((HERE.parent / 'data/camera/test').glob('AI_*.json')) if f.stem != 'AI_0' for y in json.loads(f.read_text())]       # place 0 was for practice
    key, half = bytes(32), 0.5                              # the drone hears a command every half second
    why = lambda packet: gate.Gate(key).check(packet, 5.0)[1]
    wrong_key, wrong_clock, forbidden = (why(gate.sign(b'?' * 32, 5.0, 'hold')), why(gate.sign(key, -60.0, 'hold')), why(gate.sign(key, 5.0, 'set_param', -1.0)))
    first_half_minute = lambda reason: [(5 + half * k, 'gate', reason) for k in range(60)]

    def group(m, atk, situation, what, extra=lambda i: [], attacked=True):
        _, _, _, events, ends = fly_guarded(m, atk, int(rng.integers(1 << 30)), sources, extra)
        for i, ev in enumerate(events):
            name, text = (situation[i], what[i]) if isinstance(situation, list) else (situation, what)
            yield dict(situation=name, what=text, attacked=attacked, t0=float(atk['t0'][i]), events=ev, end=ends[i])

    # flights without an attack; GPS failures come from the camera test, below
    n = NORMAL - 2
    m = gen_missions(n, rng)
    kinds = ['Link lost'] * 50 + ['Wrong key in the control station'] * 4 + ['Wrong clock in the control station'] * 4 + ['Operator mistake'] * 2
    kinds = [str(k) for k in rng.permutation(kinds + ['Normal delivery'] * (n - len(kinds)))]
    during = m['t_nom'] * rng.uniform(0.2, 0.8, n)
    harmless = {'Normal delivery': (lambda i: [], 'Nothing special.'), 'Link lost': (lambda i: [(during[i], 'link', 'link lost')], 'Out of radio range for a while.'),
                'Wrong key in the control station': (lambda i: first_half_minute(wrong_key), 'The control station had an old key for the first 30 s.'),
                'Wrong clock in the control station': (lambda i: first_half_minute(wrong_clock), 'The clock of the control station was a minute behind for the first 30 s.'),
                'Operator mistake': (lambda i: [(during[i], 'gate', forbidden)], 'The operator tried to change a setting in flight, which is not allowed.')}
    yield from group(m, no_attack(n), kinds, [harmless[k][1] for k in kinds], lambda i: harmless[kinds[i]][0](i), attacked=False)

    def attacked(n, situation, what, change=lambda a: a, noise=None):
        """n flights in which the attack starts before the flight is over: the simulator jumps ahead where a route crosses itself."""
        m = gen_missions(4 * n, rng)
        atk = make_attack(m, 'drift', rng, rate=0.2)
        length = [f['end'] for f in group(m, no_attack(4 * n), '', '')]
        keep = [i for i in range(4 * n) if atk['t0'][i] < length[i]][:n]
        assert len(keep) == n
        m, atk = ({k: v[keep] for k, v in d.items()} for d in (m, atk))
        flown, t0 = change(atk), atk['t0']
        extra = lambda i: []
        if noise == 'forbidden':
            extra = lambda i: [(t0[i], 'gate', forbidden)]
        elif noise:
            refused = gate.fly(m, atk if noise == 'no key' else dict(no_attack(n), t0=t0), noise, True, int(rng.integers(1 << 30)))[2]
            extra = lambda i: [(t, 'gate', reason) for t, reason in refused[i]]
        for i, f in enumerate(group(m, flown, situation, what, extra)):
            yield dict(f, t0=float(t0[i]))
    nothing = lambda a: no_attack(len(a['t0']))              # refused commands change nothing, so the drone flies as without an attack
    yield from attacked(3, 'Stolen key, shifts the route', 'Correctly signed commands slowly move the route sideways, 0.2 m further every second.')
    yield from attacked(2, 'Stolen key, forbidden command', 'A correctly signed command that is not on the allowed list.', nothing, 'forbidden')
    yield from attacked(3, 'Hidden drift', 'The drone drifts sideways, 0.2 m further every second, while its commands look right.', lambda a: dict(a, hidden=True))
    yield from attacked(3, 'Tampered wind correction', 'The wind correction in the autopilot was changed.', lambda a: dict(nothing(a), t0=a['t0'], rej_after=-1.0))
    yield from attacked(3, 'Forged commands', 'Someone without the key sends commands. All refused.', nothing, 'no key')
    yield from attacked(3, 'Replayed commands', 'Someone sends an old, correctly signed command again and again. All refused.', nothing, 'replay')

    for rate, count, situation, what, fake in ((1.0, 3, 'Link cut, faked GPS', 'The link is cut, 10 s later the GPS position starts to slide, 1 m further every second.', True),
                                               (0.5, 2, 'GPS receiver fails', 'No attacker: the GPS position slides, 0.5 m further every second.', False)):
        for y in rng.choice([y for y in tested if y['rate'] == rate and y['ended']], count, replace=False):
            camera, first, end = y['camera'], min(y['camera'], y['guard']), 5.0 * len(y['doubt'])       # one photo every 5 s, the last one just before landing
            ev = [(y['t0'] - layers.LINK_CUT, 'link', 'link lost')] if fake else []
            if first < end:
                alarm, home = (('camera', GPS_WRONG), FLIES_HOME) if camera == first else (('flight', DRIFTS), 'guard: flies home')
                ev += [(first, *alarm), (first, 'guard', 'guard: holds position'), (first + HOLD_S, 'guard', home)]
            if first < camera < end:
                ev += [(camera, 'camera', GPS_WRONG), (camera, 'guard', FLIES_HOME)]
            yield dict(situation=situation, what=what, attacked=fake, t0=float(y['t0']), events=ev, end=end)


def main():
    import numpy as np
    from investigate import FLIGHT, log_lines, utc
    flights = list(fly_month())
    rng = np.random.default_rng(SEED + 1)
    # every drone has a half-hour slot for each flight, so its flights cannot overlap; the seconds differ between drones, so no two flights share a name
    slots, minute = rng.choice(DRONES * DAYS * 24, len(flights), replace=False), rng.integers(0, 180, len(flights))
    log, answers = [], []
    for f, slot, m in zip(flights, slots, minute):
        assert f['end'] < 900, 'a flight must end within its slot'
        drone, day, half_hour = slot % DRONES, slot // DRONES % DAYS, slot // DRONES // DAYS
        start = datetime(2026, 11, 1, 7, tzinfo=timezone.utc) + timedelta(days=int(day), minutes=30 * int(half_hour), seconds=5 * int(m) + int(drone))
        lines = [json.loads(x) for x in log_lines(f['events'], f'SIM-0{drone + 1}', start, f['end'])]
        log += lines
        answers.append({'device.id': lines[0]['device.id'], 'flight': start.strftime(FLIGHT), 'attacked': f['attacked'], 'attack_start': utc(start, f['t0']) if f['attacked'] else None,
                        'situation': f['situation'], 'what': f['what'], 'simulated': True})
    assert len({a['flight'] for a in answers}) == len(answers) == NORMAL + 20
    log.sort(key=lambda e: e['@timestamp']); answers.sort(key=lambda a: a['flight'])          # the sort keeps the order of lines with the same time
    for name, rows in (('month.jsonl', log), ('month_answers.jsonl', answers)):
        open(HERE / name, 'w', encoding='utf8', newline='\n').writelines(json.dumps(r) + '\n' for r in rows)
    text = report(log, answers)
    open(HERE / 'month.md', 'w', encoding='utf8', newline='\n').write(text)
    print(text)


if __name__ == '__main__':
    main()
