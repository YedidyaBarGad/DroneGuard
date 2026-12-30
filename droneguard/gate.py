"""Command gate: the drone obeys a command only if it is signed with its key, fresh, and on a short list. Rules only, no AI.

Run: python gate.py     tests the gate, then flies it against labelled attacks in our own simulator (all SIMULATED), writes gate.md
It does not stop a stolen key: whoever holds the key signs validly. The route check in layers.py is there for that. A thief who only sends `hold`
stays on the route and can lock out the owner; the gate cannot prevent that either, but the log then points at the key.
"""
import hashlib, hmac, json, math
from collections import deque

ALLOWED = {'setpoint': 2, 'hold': 0, 'return_home': 0}   # command: how many numbers it takes; no settings changes or disarm over the link
MAX_AGE = 2.0     # s; the ground and drone clocks must agree at least this well
MAX_BYTES = 512


def sign(key, t, name, *args):
    """Ground side. t must grow with every command."""
    body = json.dumps([t, name, *args]).encode()
    return hmac.new(key, body, hashlib.sha256).digest() + body


class Gate:
    """One per drone, each drone with its own key."""

    def __init__(self, key):
        if len(key) < 32:
            raise ValueError('the key must be at least 32 bytes')
        # shortcut: `last` is lost on restart, so a recorded packet could be replayed once while it counts as fresh: up to 2 * MAX_AGE after it was sent,
        # if the ground clock runs ahead; store it on a real drone
        self.key, self.last = key, -math.inf
        # shortcut: remembers 256 commands, enough for 4 s at 64 a second; more when commands come faster. An older copy is then called out of order
        self.accepted = deque(maxlen=256)

    def check(self, packet, now):
        """Returns ((name, args), 'accepted') or (None, reason). Nothing in the packet is read before its signature is checked."""
        tag, body = packet[:32], packet[32:]
        if len(packet) > MAX_BYTES or not hmac.compare_digest(tag, hmac.new(self.key, body, hashlib.sha256).digest()):
            return None, 'bad signature'
        try:
            t, name, *args = json.loads(body)
            if not (isinstance(name, str) and all(type(x) in (int, float) and math.isfinite(x) for x in (t, *args))):
                return None, 'malformed'
        except (ValueError, TypeError, OverflowError):
            return None, 'malformed'
        if abs(now - t) > MAX_AGE:
            return None, 'not fresh'
        if t <= self.last:             # a copy of an obeyed command, or a new one that a later one overtook: then two senders may be using the key
            return None, 'replayed' if tag in self.accepted else 'out of order'
        if ALLOWED.get(name) != len(args):
            return None, 'not allowed'
        self.last = t
        self.accepted.append(tag)
        return (name, args), 'accepted'


def note(cmd, reason):
    """What the log gets from check()'s answer: every refusal, and every accepted command except setpoints, which come every second."""
    return reason if not cmd else None if cmd[0] == 'setpoint' else f'accepted: {cmd[0]}'


def selftest():
    import random
    key, other = bytes(range(32)), bytes(32)
    g = Gate(key)
    good = sign(key, 100.0, 'setpoint', 1.5, -2.0)
    why = lambda packet, now=100.0: g.check(packet, now)[1]
    assert why(sign(other, 100.0, 'setpoint', 1.5, -2.0)) == 'bad signature'
    assert why(good[:-1] + b'9') == why(good[:20]) == why(b'') == 'bad signature'
    assert why(sign(key, 100.0, 'setpoint', *[1.0] * MAX_BYTES)) == 'bad signature'       # too long, though signed
    assert why(good, 102.1) == why(good, 97.9) == 'not fresh'                      # too old; dated in the future
    for name, args in (('disarm', ()), ('set_param', (-0.6,)), ('setpoint', (1.0,)), ('hold', (1.0,))):
        assert why(sign(key, 100.0, name, *args)) == 'not allowed'
    for args in ((math.nan, 1.0), (math.inf, 1.0), ('1', 2.0), (None, 1.0), (True, 1.0), (10 ** 400, 1.0)):
        assert why(sign(key, 100.0, 'setpoint', *args)) == 'malformed'
    for body in (b'', b'{', b'[]', b'7', b'null', b'[100.0]', b'[100.0, ["hold"]]', b'\xff\xfe', b'[NaN, "hold"]', b'[' * 400):
        assert why(hmac.new(key, body, hashlib.sha256).digest() + body) == 'malformed', body
    assert g.check(good, 101.9) == (('setpoint', [1.5, -2.0]), 'accepted')         # none of the above locked out the real command
    assert why(good) == 'replayed' and why(sign(key, 99.9, 'hold')) == 'out of order'
    assert why(sign(key, 100.1, 'hold')) == 'accepted' and why(good) == 'replayed'
    r = random.Random(0)
    for _ in range(20000):                                                         # one changed byte anywhere is always refused
        p = bytearray(sign(key, 100.2, 'return_home')); p[r.randrange(len(p))] ^= r.randrange(1, 256)
        assert why(bytes(p)) == 'bad signature'
    try:
        Gate(b'short'); raise SystemExit('accepted a short key')
    except ValueError:
        pass


def fly(m, atk, kind, gated, seed):
    """Fly all missions with every setpoint sent as a packet. Returns the logs, what the gate answered to the attacker's packets,
    and for each flight the (time, text) of everything that goes into the log, see note()."""
    import secrets
    from collections import Counter
    import numpy as np
    from sim import simulate
    n = len(m['t_nom'])
    keys = [secrets.token_bytes(32) for _ in range(n)]
    gates, first, held, obeyed, answers, noted = [Gate(k) for k in keys], {}, {}, np.zeros((n, 2)), Counter(), [[] for _ in range(n)]

    def link(t, real, shifted):
        for i in range(n):
            on = t >= atk['t0'][i]
            sent = [(sign(keys[i], t, 'setpoint', *(shifted if kind == 'stolen key' else real)[i]), kind == 'stolen key' and on)]
            first.setdefault(i, sent[0][0])
            if on and kind == 'no key':
                sent.append((sign(b'?' * 32, t, 'setpoint', *shifted[i]), True))
            if on and kind == 'replay':
                sent.append((first[i], True))
            if on and kind == 'lockout':                       # signed with the stolen key and dated just ahead of the owner's next command
                sent.append((sign(keys[i], t + .95 * MAX_AGE, 'hold'), True))
            for packet, hostile in sent:                       # the attacker's packet arrives last: the worst case without a gate
                if gated:
                    cmd, reason = gates[i].check(packet, t)
                else:
                    _, name, *args = json.loads(packet[32:])
                    cmd, reason = (name, args), 'accepted'
                if cmd:
                    obeyed[i] = held.setdefault(i, obeyed[i].copy()) if cmd[0] == 'hold' else cmd[1]
                if text := note(cmd, reason):
                    noted[i].append((t, text))
                if hostile:
                    answers[reason] += 1
                else:
                    assert cmd or kind == 'lockout', f'the gate refused a genuine command: {reason}'
        return obeyed.copy()

    return simulate(m, atk, np.random.default_rng(seed), tmax=400.0, link=link), answers, noted


def main():
    import numpy as np
    from sim import gen_missions, make_attack, no_attack, simulate
    selftest()
    print('self-test passed')
    cells = {}
    for seed in (2026, 7, 99):
        rng = np.random.default_rng(seed)
        m = gen_missions(75, rng)
        atk = make_attack(m, 'drift', rng, rate=0.2)
        plain = lambda a: simulate(m, a, np.random.default_rng(seed), tmax=400.0)
        normal = plain(no_attack(75))

        def add(row, col, logs):
            v = logs['valid'] & (logs['time'][None] >= atk['t0'][:, None])
            peak = np.where(v, np.abs(logs['true_xt']), 0).max(1)
            cells.setdefault((row, col), []).append((np.median(peak), (~logs['valid'][:, -1]).mean()))

        add('No attack', 'without', normal)
        add('No attack', 'with', fly(m, no_attack(75), 'none', True, seed)[0])
        for kind, row in (('no key', 'Attacker without the key sends shifted setpoints'), ('replay', "Attacker replays the flight's first command"),
                          ('stolen key', 'Attacker has the key and shifts the route'), ('lockout', 'Attacker has the key and sends only `hold`')):
            a = atk if kind in ('no key', 'stolen key') else dict(no_attack(75), t0=atk['t0'])
            add(row, 'without', fly(m, a, kind, False, seed)[0])
            logs, answers, noted = fly(m, a, kind, True, seed)
            add(row, 'with', logs)
            cells[row, 'gate'] = ', '.join(answers)
            if kind == 'lockout':
                cells[row, 'gate'] += "; the owner's commands: " + ', '.join({text for flight in noted for _, text in flight if not text.startswith('accepted')})
            if kind in ('no key', 'replay'):                           # with the gate the flight is exactly the one without an attack
                T = min(logs['pos'].shape[1], normal['pos'].shape[1])
                assert (logs['pos'][:, :T] == normal['pos'][:, :T]).all()
        row, key = 'Attacker has the key and changes the wind setting', bytes(32)
        cmd, cells[row, 'gate'] = Gate(key).check(sign(key, 0.0, 'set_param', -1.0), 0.0)
        tampered = dict(no_attack(75), t0=atk['t0'], rej_after=-1.0)
        add(row, 'without', plain(tampered))
        add(row, 'with', plain(tampered if cmd else no_attack(75)))
    show = lambda c: ' / '.join(f'{x[0]:.0f}' for x in c) + ' m, ' + ' / '.join(f'{x[1] * 100:.0f}' for x in c) + '%'
    L = ['# Command gate (SIMULATED, 75 flights for each of seeds 2026 / 7 / 99)', '',
         'Cells: median worst distance off route after the attack starts, then share of flights that finished within 400 s.',
         'Without a gate, the simulated drone obeys the last command that arrives.', '',
         '| Attack | Without the gate | With the gate | Gate\'s answer to the attacker |', '|---|---|---|---|']
    for row in dict.fromkeys(k[0] for k in cells):
        L.append(f"| {row} | {show(cells[row, 'without'])} | {show(cells[row, 'with'])} | {cells.get((row, 'gate'), '-')} |")
    L += ['', 'The gate accepted every genuine command, except those of the locked-out owner. It cannot stop someone who has the key and stays on the allowed list. The route check',
          'in `layers.py` notices a shifted route. It does not notice `hold`: the drone stays where it is and the owner is locked out, with or without the gate.',
          'The log then shows the accepted `hold` commands and the refused ones of the owner, and points at the key. Not covered: jamming, flooding the link, or an attacker inside the onboard computer.',
          'Packets arrive instantly here, so delays and lost packets are not tested in flight.']
    open('gate.md', 'w', encoding='utf8').write('\n'.join(L) + '\n')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
