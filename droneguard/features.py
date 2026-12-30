"""Onboard features: computed only from what a companion computer would see
(measured position/velocity, received commands, wind estimate, accepted route, payload)."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from sim import route_geom, project

W = 15  # window (s) for trend features
FEATURES = ['speed', 'head_rate', 'accel', 'xt', 'abs_xt', 'xt_mean', 'xt_slope', 'growth',
            'cmd_gap', 'cmd_rate', 'wind_speed', 'crosswind', 'payload', 'dist_wp']


def roll_mean(x, w):
    p = np.concatenate([np.repeat(x[:, :1], w - 1, 1), x], 1)
    c = np.cumsum(np.pad(p, ((0, 0), (1, 0))), 1)
    return (c[:, w:] - c[:, :-w]) / w


def roll_slope(x, w):
    p = np.concatenate([np.repeat(x[:, :1], w - 1, 1), x], 1)
    win = sliding_window_view(p, w, axis=1)
    k = np.arange(w) - (w - 1) / 2
    return (win * k).sum(-1) / (k ** 2).sum()


def debounce(score, valid, k=3):
    """Alarm needs k consecutive seconds above threshold -> use the min over the last k."""
    s = np.where(valid, score, -np.inf)
    p = np.concatenate([np.full((len(s), k - 1), -np.inf), s], 1)
    return sliding_window_view(p, k, axis=1).min(-1)


def compute_features(logs, m):
    g = route_geom(m['wps'])
    pr = project(logs['mpos'], g)
    xt = pr['xt']
    vel = logs['mvel']
    speed = np.linalg.norm(vel, axis=2)
    ang = np.arctan2(vel[..., 1], vel[..., 0])
    dang = np.diff(ang, axis=1, prepend=ang[:, :1])
    dang = (dang + np.pi) % (2 * np.pi) - np.pi
    head_rate = roll_mean(np.abs(np.degrees(dang)), 3)
    accel = np.linalg.norm(np.diff(vel, axis=1, prepend=vel[:, :1]), axis=2)
    xt_mean = roll_mean(xt, W)
    xt_slope = roll_slope(xt, W)
    wh = logs['wind_hat']
    f = dict(
        speed=speed, head_rate=head_rate, accel=accel, xt=xt, abs_xt=np.abs(xt),
        xt_mean=xt_mean, xt_slope=xt_slope, growth=xt_slope * np.sign(xt_mean),
        cmd_gap=np.linalg.norm(logs['sp'] - logs['mpos'], axis=2), cmd_rate=logs['cmds'],
        wind_speed=np.linalg.norm(wh, axis=2), crosswind=(wh * pr['normal']).sum(-1),
        payload=np.repeat(m['payload'][:, None], xt.shape[1], 1), dist_wp=np.minimum(pr['d_wp'], 60.0))
    f['xt5'] = roll_mean(xt, 5)
    return f
