"""2D quadcopter simulator (batched with numpy) for the DroneGuard experiment.

SIMULATED data only: a generic simulated quadcopter flying a 4-leg route under wind,
gusts, payload-dependent response and correlated GPS noise. "Attacks" are injected
into the owner's own simulation by a labeled test harness (see `attack_offset`).
"""
import numpy as np

DT = 0.5          # integration step (s)
LOG_EVERY = 2     # log at 1 Hz
TMAX = 300.0      # max mission time (s)
L_AHEAD = 15.0    # lookahead distance of the route follower (m)
VMAX = 10.0       # cruise speed over ground (m/s)
# The autopilot is a simple copy of PX4's: position error -> speed -> acceleration, with PX4's default gains
# (docs.px4.io, MPC_XY_P, MPC_XY_VEL_P_ACC, MPC_XY_VEL_I_ACC). The drone is a DJI Matrice 350 by its data sheet.
# Checked against real flights: autopilot.md
KP_POS, KP_VEL, KI_VEL = 0.95, 1.8, 0.4
MAX_ACC = 9.81 * np.tan(np.radians(30))   # it leans at most 30 degrees (m/s2)
DRAG = MAX_ACC / 23.0                     # air resistance (1/s): at full lean it flies 23 m/s
MASS = 6.47                               # without payload (kg)
NLEG = 4
HOLD_S = 5.0      # playbook: hold time before returning home (s)
HOME_R = 10.0     # within this distance of home counts as arrived (m)


def gen_missions(n, rng, perturb=False):
    """Random routes and conditions. perturb=True makes wind/gusts/GPS noise harsher
    (used to test robustness without retraining or retuning)."""
    wps = np.zeros((n, NLEG + 1, 2))
    head = rng.uniform(0, 2 * np.pi, n)
    for k in range(NLEG):
        if k > 0:
            head = head + np.radians(rng.uniform(30, 120, n)) * rng.choice([-1, 1], n)
        length = rng.uniform(300, 500, n)
        wps[:, k + 1, 0] = wps[:, k, 0] + length * np.cos(head)
        wps[:, k + 1, 1] = wps[:, k, 1] + length * np.sin(head)
    ws = rng.uniform(0, 8, n)
    wd = rng.uniform(0, 2 * np.pi, n)
    gust = rng.uniform(0.5, 2.0, n)
    gps = rng.uniform(0.6, 1.2, n)
    if perturb:
        ws, gust, gps = ws * 1.6, gust * 1.5, gps * 1.5
    payload = rng.uniform(0, 3, n)
    total = np.linalg.norm(np.diff(wps, axis=1), axis=2).sum(1)
    return dict(wps=wps, wind_base=np.stack([ws * np.cos(wd), ws * np.sin(wd)], 1),
                gust=gust, gps=gps, payload=payload, t_nom=total / 9.0)


def no_attack(n):
    z = np.zeros(n)
    return dict(kind=np.zeros(n, int), t0=z + 1e9, rate=z, side=z + 1, mag=z, dur=z)


def make_attack(m, kind, rng, rate=None, side=1.0, frac=(0.2, 0.5), mag=15.0, dur=8.0):
    """kind: 'drift' (valid-key slow sideways drift of the commanded setpoint) or
    'burst' (short large sideways offset)."""
    n = len(m['t_nom'])
    a = no_attack(n)
    a['kind'][:] = 1 if kind == 'drift' else 2
    a['t0'] = m['t_nom'] * rng.uniform(frac[0], frac[1], n)
    a['rate'] = np.full(n, rate if rate is not None else 0.0)
    a['side'] = np.full(n, side)
    a['mag'] = np.full(n, mag)
    a['dur'] = np.full(n, dur)
    return a


def attack_offset(a, t):
    drift = a['side'] * np.minimum(a['rate'] * np.maximum(0.0, t - a['t0']), 60.0)
    burst = a['side'] * a['mag'] * ((t >= a['t0']) & (t < a['t0'] + a['dur']))
    return np.where(a['kind'] == 1, drift, np.where(a['kind'] == 2, burst, 0.0))


def route_geom(wps):
    A = wps[:, :-1]
    d = wps[:, 1:] - A
    ln = np.linalg.norm(d, axis=2)
    u = d / ln[..., None]
    cum = np.concatenate([np.zeros((len(wps), 1)), np.cumsum(ln, 1)[:, :-1]], 1)
    return dict(A=A, B=wps[:, 1:], u=u, ln=ln, cum=cum, total=ln.sum(1))


def project(pos, g):
    """pos (N,M,2). Returns signed cross-track (left positive), arc position, segment index,
    left normal of the segment, and distance to the segment end waypoint."""
    A, B, u, ln = g['A'], g['B'], g['u'], g['ln']
    rel = pos[:, :, None, :] - A[:, None]
    t = np.clip((rel * u[:, None]).sum(-1), 0, ln[:, None])
    proj = A[:, None] + u[:, None] * t[..., None]
    dist = np.linalg.norm(pos[:, :, None, :] - proj, axis=3)
    idx = dist.argmin(2)
    take = lambda x: np.take_along_axis(x, idx[..., None], 2)[..., 0]
    ui = np.take_along_axis(np.broadcast_to(u[:, None], (*idx.shape, *u.shape[1:])),
                            idx[..., None, None], 2)[:, :, 0]
    pi = np.take_along_axis(proj, idx[..., None, None], 2)[:, :, 0]
    r = pos - pi
    xt = ui[..., 0] * r[..., 1] - ui[..., 1] * r[..., 0]
    arc = np.take_along_axis(np.broadcast_to(g['cum'][:, None], t.shape), idx[..., None], 2)[..., 0] + take(t)
    Bi = np.take_along_axis(np.broadcast_to(B[:, None], (*idx.shape, *B.shape[1:])),
                            idx[..., None, None], 2)[:, :, 0]
    return dict(xt=xt, arc=arc, idx=idx, normal=np.stack([-ui[..., 1], ui[..., 0]], -1),
                d_wp=np.linalg.norm(Bi - pos, axis=-1))


def point_at(arc, g):
    arc = np.minimum(arc, g['total'])
    j = np.minimum((g['cum'][:, 1:] <= arc[:, None]).sum(1), g['u'].shape[1] - 1)
    r = np.arange(len(arc))
    p = g['A'][r, j] + g['u'][r, j] * (arc - g['cum'][r, j])[:, None]
    n = np.stack([-g['u'][r, j, 1], g['u'][r, j, 0]], 1)
    return p, n


def cap(x, limit):
    return x * np.minimum(1.0, limit / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9))


def simulate(m, atk, rng, respond_at=None, tmax=TMAX, link=None, gps=None):
    """Simulate all missions in the batch. Returns logs at 1 Hz, shape (N,T,...).

    Optional attack keys (tampered onboard settings, invisible in the command stream):
      hidden=True      the offset is applied but the logged setpoint stays on the route
      rej_after=x      the autopilot's wind correction is multiplied by x after t0; -1 = it pushes the wrong way
    respond_at: per-flight time (s, inf = never) when the guard takes over: hold HOLD_S seconds,
    then fly straight home. Assumes the guard can bypass the tampered settings.
    link(t, real, shifted): returns the setpoints the drone obeys, see gate.py; None = it obeys the shifted ones.
    gps(t, pos, done, own): error of the position and of the speed the drone reads, and which drones ignore GPS, see ../camera/camera.py; None = none.
    It may lower respond_at in place. own: speed the drone works out without GPS, from its speed through the air and its last wind estimate.
    shortcut: leaning takes no time and the drone does not slow down before corners; add both when fast manoeuvres matter."""
    n = len(m['t_nom'])
    g = route_geom(m['wps'])
    drag = DRAG / (1 + m['payload'][:, None] / MASS)          # wind moves a heavier drone less
    pos = m['wps'][:, 0].copy()
    vel, push = np.zeros((n, 2)), np.zeros((n, 2))          # speed over ground; learned correction against steady wind (m/s2)
    gust = rng.normal(size=(n, 2)) * m['gust'][:, None]
    wind_hat = m['wind_base'].copy()
    gps_n = np.zeros((n, 2))
    done = np.zeros(n, bool)
    respond_at = np.full(n, np.inf) if respond_at is None else np.asarray(respond_at, float)
    hold_pos = pos.copy()
    keys = ['mpos', 'mvel', 'sp', 'wind_hat', 'true_xt', 'cmds', 'valid', 'pos', 'mode']
    out = {k: [] for k in keys}
    for step in range(int(tmax / DT)):
        t = step * DT
        wind = m['wind_base'] + gust
        err, err_v, blind = (0.0, 0.0, np.zeros(n, bool)) if gps is None else gps(t, pos, done, vel - wind + wind_hat)
        seen = pos + err                       # where the drone believes it is
        pr = project(seen[:, None], g)
        arc = pr['arc'][:, 0]
        guard = t >= respond_at
        going_home = t >= respond_at + HOLD_S
        hold_pos = np.where(guard[:, None], hold_pos, seen)
        done |= ~guard & (arc >= g['total'] - 8)
        done |= going_home & (np.linalg.norm(seen - m['wps'][:, 0], axis=1) < HOME_R)
        p_sp, nrm = point_at(arc + L_AHEAD, g)
        off = attack_offset(atk, t)
        sp = p_sp + nrm * off[:, None]
        if link is not None:
            sp = link(t, p_sp, sp)
        rej = np.where(~guard & (t >= atk['t0']), atk.get('rej_after', 1.0), 1.0)[:, None]
        target = np.where(guard[:, None], np.where(going_home[:, None], m['wps'][:, 0], hold_pos), sp)
        for _ in range(5):                     # the controller needs shorter steps than the rest
            speed = np.where(blind[:, None], vel - wind + wind_hat, vel + err_v)      # as the drone measures it
            miss = cap(KP_POS * (target - pos - err), VMAX) - speed
            acc = cap(KP_VEL * miss + rej * push, MAX_ACC)
            push = np.clip(push + KI_VEL * miss * DT / 5, -MAX_ACC, MAX_ACC)
            vel = vel + (acc - drag * (vel - wind)) * DT / 5
            pos = pos + vel * DT / 5
        gust += -gust / 20.0 * DT + m['gust'][:, None] * np.sqrt(2 * DT / 20.0) * rng.normal(size=(n, 2))
        wind_hat += 0.1 * ((wind + err_v + 0.7 * rng.normal(size=(n, 2))) - wind_hat) * ~blind[:, None]      # wind is measured with GPS
        gps_n = 0.95 * gps_n + np.sqrt(1 - 0.95 ** 2) * m['gps'][:, None] * rng.normal(size=(n, 2))
        if step % LOG_EVERY == 0:
            burst_on = (atk['kind'] == 2) & (t >= atk['t0']) & (t < atk['t0'] + atk['dur'])
            out['mpos'].append(pos + err + gps_n)
            out['mvel'].append(vel + err_v + 0.3 * rng.normal(size=(n, 2)))
            out['sp'].append(p_sp if atk.get('hidden') else sp)
            out['wind_hat'].append(wind_hat.copy())
            out['true_xt'].append(project(pos[:, None], g)['xt'][:, 0])
            out['cmds'].append(rng.poisson(1.0 + 3.0 * burst_on).astype(float))
            out['valid'].append(~done)
            out['pos'].append(pos.copy())
            out['mode'].append(guard.astype(int) + going_home)   # 0 mission, 1 hold, 2 return home
        if done.all():
            break
    logs = {k: np.stack(v, 1) for k, v in out.items()}
    logs['time'] = np.arange(logs['valid'].shape[1]) * DT * LOG_EVERY
    return logs
