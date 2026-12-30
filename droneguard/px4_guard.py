"""The guard for a real autopilot. It sits between the drone's radio and PX4 and speaks MAVLink, the message format real drones use. Rules only, no AI.

Radio -> guard -> PX4. before_takeoff() compares PX4's settings with the approved ones. radio() decides which packets PX4 gets to see. autopilot() listens to PX4 and takes over when the drone leaves its route.
Its events go into the same report, log and rules as those of the simulator (investigate.py, rules/).

Run: python px4_guard.py     tests it without PX4. px4_flights.py flies it. Needs ../requirements-px4.txt
"""
import hashlib, hmac, math, os, struct, time
from collections import deque
os.environ.update(MAVLINK20='1', MAVLINK_DIALECT='common')
import numpy as np
from pymavlink.dialects.v20 import common as mav
from gate import MAX_AGE
from sim import HOLD_S, route_geom

OFF_ROUTE = 5.0      # m and
FOR = 3.0            # s, the same limit as in the simulator (layers.py)
LINK_LOST = 10.0     # s without a genuine packet
READ_SETTINGS = 15.0 # s in the air; after that the guard flies home with what it knows
CHECK = 60.0         # s on the ground; after that it may not start
ASK_AGAIN = 3.0      # s of silence. PX4 sends its 970 settings within half a second, and some of these messages can get lost
# The order and its 7 parameters. Hold is PX4's flight mode 4, 3: it answers "not supported" to MAVLink's own hold order, NAV_LOITER_UNLIM.
HOLD = mav.MAV_CMD_DO_SET_MODE, mav.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED, 4, 3, 0, 0, 0, 0
HOME = mav.MAV_CMD_NAV_RETURN_TO_LAUNCH, 0, 0, 0, 0, 0, 0, 0
ALLOWED = {HOLD: 'hold', HOME: 'return_home'}      # exactly these: another parameter could mean another flight mode or place. The route is loaded before take-off
# What PX4 changes by itself, out of about 970 settings. Measured on its simulated drone; T_HI follows from T_LO, which is full after 71 minutes of flight.
COUNTERS = '_HASH_CHECK', 'COM_FLIGHT_UUID', 'LND_FLIGHT_T_LO', 'LND_FLIGHT_T_HI'      # checksum, flight number, flight time: they do not steer the drone
# Corrections for its sensors, mostly made after a flight. They do steer the drone: ignored, they would be a place to hide a change. So before take-off they are put back, without an alarm.
# shortcut: only the sensors of the simulated drone, measure again on a drone with others
CORRECTIONS = 'CAL_BARO0_OFF', 'EKF2_SENS_EN', 'CAL_ACC0_PRIO', 'CAL_ACC0_XOFF', 'CAL_ACC0_YOFF', 'CAL_ACC0_ZOFF'
IN_FLIGHT = *COUNTERS, 'CAL_BARO0_OFF'


def clock():
    return int((time.time() - 1420070400) * 1e5)                          # MAVLink's: 10 microseconds since 2015


def metres(lat, lon, home):
    """North and east of home, from degrees * 1e7."""
    return (lat - home[0]) / 1e7 * 111320, (lon - home[1]) / 1e7 * 111320 * math.cos(math.radians(home[0] / 1e7))


def nearest(point, route):
    """The point of the route that is nearest. project() in sim.py gives only the sideways distance, so a drone that flies on past the last corner would look fine."""
    a, u, ln = route['A'][0], route['u'][0], route['ln'][0]
    on = a + u * np.clip(((point - a) * u).sum(1), 0, ln)[:, None]
    return on[np.linalg.norm(on - point, axis=1).argmin()]


class Station:
    """The ground side. Without a key it can send, but not sign."""

    def __init__(self, key=None):
        self.out = mav.MAVLink(None, srcSystem=255, srcComponent=190)
        self.out.signing.secret_key, self.out.signing.sign_outgoing = key, key is not None

    def pack(self, m):
        self.out.signing.timestamp = max(self.out.signing.timestamp, clock())
        return m.pack(self.out)

    def command(self, order, px4=1):
        return self.pack(self.out.command_long_encode(px4, 1, order[0], 0, *order[1:]))


class Px4Guard:
    """home: (lat, lon) in degrees * 1e7. route: metres north and east of it, approved before take-off.
    approved: PX4's settings at that time, {name: (4 raw bytes, type)}, copied when the route is loaded: PX4 lists only settings in use. px4: the autopilot's MAVLink number."""

    def __init__(self, key, home, route, approved, px4=1):
        self.key, self.home, self.route, self.approved, self.px4 = key, home, route_geom(np.array([route], float)), approved, px4
        self.events, self.last, self.accepted = [], 0, deque(maxlen=256)
        self.heard = self.out_since = self.way_home = self.took_over = self.settings_done = self.going_home = None
        self.link_lost = self.flying = self.climbed = self.called_home = False
        self.checking = self.cleared = None                                         # cleared: may it start? None = not known (yet)
        self.found, self.seen, self.total, self.here = {}, set(), math.inf, (0.0, 0.0)
        self.read, self.write = mav.MAVLink(None), mav.MAVLink(None, srcSystem=px4, srcComponent=mav.MAV_COMP_ID_ONBOARD_COMPUTER)

    def note(self, t, source, text):
        self.events.append((t, source, text))

    # --- the settings

    def ask(self, t):
        self.found, self.seen, self.total = {}, set(), math.inf
        return self.ask_again(t, now=True)

    def ask_again(self, t, now=False):
        """Keeps what it has heard already."""
        if not now and t - self.last_word < ASK_AGAIN:
            return []
        self.last_word = t
        return [self.write.param_request_list_encode(self.px4, 1).pack(self.write)]

    def hear(self, m, t):
        """True when PX4 has sent all its settings."""
        if m.get_type() == 'PARAM_VALUE':
            self.total, self.last_word = m.param_count, t
            if m.param_index < self.total: self.seen.add(m.param_index)
            self.found[m.param_id] = bytes(m.get_msgbuf()[10:14])
        return len(self.seen) >= self.total

    def differ(self, but):
        return sorted(n for n, raw in self.found.items() if n not in but and (n not in self.approved or raw != self.approved[n][0]))

    def put_back(self, names):
        return [self.write.param_set_encode(self.px4, 1, n.encode(), struct.unpack('<f', self.approved[n][0])[0], self.approved[n][1]).pack(self.write) for n in names]

    def before_takeoff(self, t):
        """The people at the drone ask whether it may start. They wait for `cleared`, and start it only if that is True."""
        self.checking, self.cleared = t, None
        return self.ask(t)

    def check_settings(self, m, t):
        complete, late = self.hear(m, t), t - self.checking >= CHECK
        if not complete and not late:
            return self.ask_again(t)
        wrong = self.differ(COUNTERS)
        bad = [n for n in wrong if n not in CORRECTIONS or n not in self.approved]
        if bad or late:                                                             # it could not read them, or PX4 does not take the approved ones: no start either
            self.cleared = False
            self.note(t, 'settings', 'not the approved settings: ' + ', '.join(bad) if bad else 'the settings could not be checked'); self.note(t, 'guard', 'guard: stays on the ground')
        elif wrong:                                                                 # then read them all again: only what PX4 reports counts
            self.note(t, 'guard', "guard: puts back PX4's own corrections: " + ', '.join(wrong))
            return self.put_back(wrong) + self.ask(t)
        else:
            self.cleared = True
        return []

    # --- from the radio

    def radio(self, packet, t):
        """The packet if PX4 may have it, else None."""
        name, reason = self.check(packet)
        if name:
            self.heard = t
            if self.link_lost: self.link_lost = False; self.note(t, 'guard', 'guard: link is back')
        if name == 'return_home': self.called_home = True
        if name != 'heartbeat': self.note(t, 'gate', reason)
        return packet if name else None

    def check(self, packet):
        """The rules of gate.py for MAVLink 2 packets: (what it is, 'accepted: ...') or (None, reason). Nothing is read before the signature is checked.
        pymavlink could check it, but version 2.4.50 remembers a packet's time first: a forged one dated ahead would lock out the owner."""
        if len(packet) < 25 or packet[0] != mav.PROTOCOL_MARKER_V2 or not hmac.compare_digest(hashlib.sha256(self.key + packet[:-6]).digest()[:6], packet[-6:]):
            return None, 'bad signature'
        tag, t = packet[-6:], int.from_bytes(packet[-12:-6], 'little')
        if abs(clock() - t) > MAX_AGE * 1e5:
            return None, 'not fresh'
        if t <= self.last:
            return None, 'replayed' if tag in self.accepted else 'out of order'
        try:
            if len(packet) != packet[1] + 25: raise mav.MAVError('more than one message')
            m = self.read.decode(bytearray(packet))
        except (mav.MAVError, struct.error):
            return None, 'malformed'
        name = 'heartbeat' if m.get_type() == 'HEARTBEAT' else ALLOWED.get((m.command, *(getattr(m, f'param{i}') for i in range(1, 8)))) if m.get_type() == 'COMMAND_LONG' else None
        if not name:
            return None, 'not allowed'
        self.last = t
        self.accepted.append(tag)
        return name, f'accepted: {name}'

    # --- from PX4

    def autopilot(self, m, t):
        """Watches one message from PX4. Returns the packets the guard sends to it."""
        kind = m.get_type()
        if kind == 'EXTENDED_SYS_STATE':
            if m.landed_state in (mav.MAV_LANDED_STATE_TAKEOFF, mav.MAV_LANDED_STATE_IN_AIR):
                self.flying, self.climbed = True, m.landed_state == mav.MAV_LANDED_STATE_IN_AIR
            elif self.flying and m.landed_state == mav.MAV_LANDED_STATE_ON_GROUND:
                self.flying = False
                if self.going_home: self.note(t, 'guard', 'guard: landed')
        if not self.flying:
            return self.check_settings(m, t) if self.checking is not None and self.cleared is None else []
        if self.heard is not None and not self.link_lost and t - self.heard > LINK_LOST:
            self.link_lost = True; self.note(t, 'link', 'link lost')
        if self.took_over is not None:
            return self.bring_home(m, t)
        # the receiver's own position: PX4's calculated one also depends on settings. Not while it climbs: real PX4 needs that time to learn the wind,
        # and 8 m/s blew it 8 m aside. So a drone that drifts from the start is noticed only after the climb
        if kind == 'GPS_RAW_INT' and self.climbed:
            self.here = metres(m.lat, m.lon, self.home)
            off = math.dist(self.here, nearest(self.here, self.route))
            if self.called_home:                   # it needs about 7 m along its route to brake, and then flies straight home from there, not from where it was called
                if off <= OFF_ROUTE and math.hypot(*self.here) > 1: self.way_home = route_geom(np.array([[self.here, (0.0, 0.0)]]))
                if self.way_home: off = min(off, math.dist(self.here, nearest(self.here, self.way_home)))
            if off <= OFF_ROUTE:
                self.out_since = None
            elif self.out_since is None:
                self.out_since = t
            elif t - self.out_since >= FOR:
                self.took_over = t
                self.note(t, 'flight', 'more than 5 m off the approved route'); self.note(t, 'guard', 'guard: holds position')
                return [self.order(HOLD), *self.ask(t)]
        return []

    def bring_home(self, m, t):
        """Ordering a drone home is not enough when its settings were changed: real PX4 says yes and drifts on (px4_flights.md). So they are put back first."""
        if self.going_home:
            return []
        if self.settings_done is None:
            complete, late = self.hear(m, t), t - self.took_over >= READ_SETTINGS
            if not complete and not late:
                return self.ask_again(t)
            changed = [n for n in self.differ(IN_FLIGHT) if n in self.approved]
            if changed: self.note(t, 'guard', 'guard: puts back changed settings: ' + ', '.join(changed))
            if changed and not late:
                return self.put_back(changed) + self.ask(t)                          # then read them again: the order to change them can get lost too
            self.settings_done = t
            unknown = [] if complete else [n for n in self.approved if n not in self.found and n not in IN_FLIGHT]
            if unknown: self.note(t, 'guard', f'guard: PX4 did not report {len(unknown)} settings, sends the approved ones')
            return self.put_back(changed + unknown)
        if t - self.took_over < HOLD_S or t - self.settings_done < 1:
            return []
        self.going_home = t
        self.note(t, 'guard', 'guard: flies home')
        return [self.order(HOME)]

    def order(self, order):
        return self.write.command_long_encode(self.px4, 1, order[0], 0, *order[1:]).pack(self.write)


def selftest():
    key, px4 = bytes(range(32)), mav.MAVLink(None, srcSystem=1, srcComponent=1)
    home, route, approved = (473977434, 85455940), [(0, 0), (100, 0), (100, 100)], {'MPC_XY_P': (struct.pack('<f', .95), 9), 'NAV_DLL_ACT': (struct.pack('<i', -1), 6), 'CAL_BARO0_OFF': (bytes(4), 9)}
    new = lambda: Px4Guard(key, home, route, approved)
    say = lambda m: mav.MAVLink(None).decode(bytearray(m.pack(px4)))
    at = lambda north, east: say(px4.gps_raw_int_encode(0, 3, round(home[0] + north / 111320 * 1e7), round(home[1] + east / 111320 / math.cos(math.radians(home[0] / 1e7)) * 1e7), 0, 0, 0, 0, 0, 9))
    state = lambda s: say(px4.extended_sys_state_encode(0, s))
    setting = lambda name, raw, kind, i: say(px4.param_value_encode(name.encode(), struct.unpack('<f', raw)[0], kind, 3, i))
    orders = lambda packets: [(m.get_type(), getattr(m, 'command', None), getattr(m, 'param_id', None)) for m in (mav.MAVLink(None).decode(bytearray(p)) for p in packets)]

    # the radio
    g, owner, thief, stranger = new(), Station(key), Station(key), Station(bytes(32))
    why = lambda packet: g.check(packet)[1]
    good = owner.command(HOME)
    assert why(Station().command(HOME)) == why(stranger.command(HOME)) == why(b'') == why(good[:-1]) == why(good + good) == 'bad signature'
    changed = bytearray(good); changed[12] ^= 1
    assert why(bytes(changed)) == 'bad signature'
    stranger.out.signing.timestamp += 10 ** 9; assert why(stranger.command(HOME)) == 'bad signature'      # forged and dated ahead: must not lock out the owner
    assert why(good) == 'accepted: return_home' and why(good) == 'replayed'
    assert why(owner.command(HOLD)) == 'accepted: hold'
    early, late = owner.command(HOLD), owner.command(HOME)
    assert why(late) == 'accepted: return_home' and why(early) == 'out of order'
    old = Station(key); old.pack = lambda m: m.pack(old.out)
    for seconds in (-3, 3): old.out.signing.timestamp = clock() + round(seconds * 1e5); assert why(old.command(HOME)) == 'not fresh'
    for m in (px4.param_set_encode(1, 1, b'MPC_XY_P', 0, 9), px4.command_int_encode(1, 1, 0, mav.MAV_CMD_DO_REPOSITION, 0, 0, 0, 1, 0, 0, 0, 0, 0), px4.setup_signing_encode(1, 1, bytes(32), 0),
              px4.command_long_encode(1, 1, mav.MAV_CMD_COMPONENT_ARM_DISARM, 0, 0, 21196, 0, 0, 0, 0, 0)):
        assert why(thief.pack(m)) == 'not allowed', m
    for order in ((*HOME[:5], 47.5, 8.6, 400), (*HOME[:7], 400), (*HOLD[:5], 47.5, 8.6, 400), (*HOLD[:2], 6, 0, 0, 0, 0, 0), (*HOLD[:4], math.nan, 0, 0, 0), (mav.MAV_CMD_NAV_LOITER_UNLIM, 0, 0, 0, 0, 47.5, 8.6, 400)):
        assert why(thief.command(order)) == 'not allowed', order                  # with a place, another flight mode or any other parameter
    beat = lambda: owner.pack(px4.heartbeat_encode(6, 8, 0, 0, 4))
    g = new(); packet = beat(); assert g.radio(packet, 1) == packet and g.radio(Station().command(HOME), 2) is None and [e[1:] for e in g.events] == [('gate', 'bad signature')]

    # before take-off: only the approved settings may start. PX4's own corrections are put back and read again, its counters do not matter
    P, N, B, H = ('MPC_XY_P', *approved['MPC_XY_P']), ('NAV_DLL_ACT', *approved['NAV_DLL_ACT']), ('CAL_BARO0_OFF', *approved['CAL_BARO0_OFF']), ('_HASH_CHECK', b'1234', 5)
    tell = lambda g, t, *settings: [x for i, (name, raw, kind) in enumerate(settings) for x in orders(g.autopilot(say(px4.param_value_encode(name.encode(), struct.unpack('<f', raw)[0], kind, len(settings), i)), t))]
    ASK = [('PARAM_REQUEST_LIST', None, None)]
    g = new(); assert g.autopilot(setting(*P, 0), 0) == [] and g.cleared is None and orders(g.before_takeoff(1)) == ASK
    assert tell(g, 2, P, N, B, H) == [] and g.cleared is True and g.events == []
    for listed in ((('MPC_XY_P', bytes(4), 9), N, B), (P, N, B, ('NEW_NAME', bytes(4), 9)), (('MPC_XY_P', bytes(4), 9), N, ('CAL_BARO0_OFF', b'1234', 9))):
        g = new(); g.before_takeoff(1); assert tell(g, 2, *listed) == [] and g.cleared is False and [e[1] for e in g.events] == ['settings', 'guard']
    moved = P, N, ('CAL_BARO0_OFF', b'1234', 9)
    g = new(); g.before_takeoff(1); assert tell(g, 2, *moved) == [('PARAM_SET', None, 'CAL_BARO0_OFF')] + ASK and g.cleared is None
    g.autopilot(setting(*P, 0), 3); g.autopilot(setting(*N, 1), 3); assert g.cleared is None and tell(g, 4, P, N, B) == [] and g.cleared is True and [e[1] for e in g.events] == ['guard']
    g = new(); g.before_takeoff(1); tell(g, 2, *moved); assert tell(g, 61, *moved) == [] and g.cleared is False       # PX4 does not take them
    g = new(); g.before_takeoff(1); assert orders(g.autopilot(state(1), 60)) == ASK and g.cleared is None and g.autopilot(state(1), 61) == [] and g.cleared is False      # PX4 does not answer
    assert orders(g.before_takeoff(70)) == ASK and tell(g, 71, P, N, B) == [] and g.cleared is True                     # a second try may pass

    g = new(); g.before_takeoff(1); g.autopilot(setting(*P, 0), 2); g.autopilot(setting(*B, 2), 2)                       # one message got lost: ask again, keep the others
    assert g.autopilot(state(1), 4) == [] and orders(g.autopilot(state(1), 5)) == ASK and g.autopilot(state(1), 6) == [] and g.cleared is None
    g.autopilot(setting('NAV_DLL_ACT', bytes(4), 6, 1), 6); assert g.cleared is False                                   # and the lost one was the changed one

    # a normal flight, with a lost link: no alarm, also at the corner and for two bad seconds
    g = new(); g.radio(beat(), 0)
    assert g.autopilot(at(50, 9), 0) == []                                # not flying yet
    g.autopilot(state(3), 1)
    for t in (1, 3, 5, 7): assert g.autopilot(at(0, 9), t) == []            # blown aside while it climbs
    g.autopilot(state(2), 7)
    for t, where in ((8, (50, 1)), (9, (50, 9)), (11, (50, 9)), (11.5, (99, 1)), (17, (100, 60)), (18, (100, 99))): assert g.autopilot(at(*where), t) == []
    assert [e[1:] for e in g.events] == [('link', 'link lost')]

    # the owner calls it home: braking and the straight way home are not an alarm, leaving that way is
    g = new(); g.autopilot(state(2), 0); g.autopilot(at(100, 50), 1); g.radio(owner.command(HOME), 2)
    for t in range(3, 9): assert g.autopilot(at(100, min(58, 50 + 4 * (t - 3))), t) == []
    for t in range(9, 59): assert g.autopilot(at(100 * (1 - (t - 9) / 50), 58 * (1 - (t - 9) / 50)), t) == [], t
    g = new(); g.autopilot(state(2), 0); g.autopilot(at(100, 100), 1); assert g.radio(owner.command(HOME), 2)
    for t in range(3, 9): assert g.autopilot(at(100 - 10 * (t - 3), 100 - 10 * (t - 3)), t) == []
    assert [g.autopilot(at(80, 20), t) != [] for t in (9, 10, 11, 12)] == [False, False, False, True]

    # drifting: also past the end of the route, where the sideways distance is zero. The settings were right at take-off, so they must be read again
    for where in ((50, 9), (100, 120)):
        g = new(); g.before_takeoff(-2); tell(g, -1, P, N, B); g.autopilot(state(2), 0)
        assert [orders(g.autopilot(at(*where), t)) for t in (1, 2, 3)] == [[], [], []]
        assert orders(g.autopilot(at(*where), 4)) == [('COMMAND_LONG', HOLD[0], None), ('PARAM_REQUEST_LIST', None, None)]
    for i, (name, raw, kind) in enumerate((('MPC_XY_P', bytes(4), 9), ('NAV_DLL_ACT', struct.pack('<i', -1), 6), ('CAL_BARO0_OFF', b'1234', 9))): sent = orders(g.autopilot(setting(name, raw, kind, i), 5 + i)); assert sent == ([('PARAM_SET', None, 'MPC_XY_P')] + ASK if i == 2 else [])      # only the one that differs
    assert tell(g, 8, P, N, B) == [] and g.autopilot(at(50, 9), 8.5) == [] and orders(g.autopilot(at(50, 9), 9)) == [('COMMAND_LONG', HOME[0], None)]
    assert g.autopilot(at(50, 99), 10) == [] and g.autopilot(state(1), 60) == []
    assert [e[2] for e in g.events] == ['more than 5 m off the approved route', 'guard: holds position', 'guard: puts back changed settings: MPC_XY_P', 'guard: flies home', 'guard: landed']
    g = new(); g.autopilot(state(2), 0); [g.autopilot(at(50, 9), t) for t in (1, 4)]                                 # PX4 never answers: it gets the approved settings unseen, and home
    assert g.autopilot(at(50, 9), 6) == [] and orders(g.autopilot(at(50, 9), 7)) == orders(g.autopilot(at(50, 9), 18)) == ASK
    assert orders(g.autopilot(at(50, 9), 19)) == [('PARAM_SET', None, 'MPC_XY_P'), ('PARAM_SET', None, 'NAV_DLL_ACT')] and g.autopilot(at(50, 9), 19.5) == []
    assert orders(g.autopilot(at(50, 9), 20)) == [('COMMAND_LONG', HOME[0], None)]
    g = new(); g.autopilot(state(2), 0); [g.autopilot(at(50, 9), t) for t in (1, 4)]; bad = ('MPC_XY_P', bytes(4), 9)     # the order to put it back got lost: once more
    assert tell(g, 5, bad, N, B) == tell(g, 6, bad, N, B) == [('PARAM_SET', None, 'MPC_XY_P')] + ASK and tell(g, 7, P, N, B) == [] and g.settings_done == 7


if __name__ == '__main__':
    selftest()
    print('self-test passed')
