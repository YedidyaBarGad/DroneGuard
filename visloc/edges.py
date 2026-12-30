"""Non-AI opponent: matches edges and outlines at a known scale and direction.

Each image becomes a grid of edge directions (histogram of oriented gradients), ignoring colour, brightness and whether an
edge goes dark-to-light or light-to-dark. The photo's grid is slid over the map's grid (normalised correlation).

NO FLIGHT DATA was used to build or tune this. Settings are the standard HOG values (Dalal & Triggs 2005): 9 directions,
8-pixel cells, clipping at 0.2.
"""
import cv2, numpy as np
RES, BINS, CELL, STEP, CLIP = 0.6, 9, 8, 4, 0.2        # metres per pixel, directions, cell size, grid step (pixels), clipping
NOISE = 2.0                                            # assumed camera noise per original pixel, grey levels out of 255
NOISE_RES = NOISE / 2                                  # left at RES: the 0.3 m map is averaged over 2 x 2 pixels, photos over more
#                                                        (both assumed in advance, not measured on flight data)


def outlines(img, floor=None, step=STEP):
    """Image at RES metres per pixel -> (rows, cols, BINS) edge-direction grid, one row/col per step pixels.
    Edges no stronger than camera noise are faded out; otherwise water and bare fields would fill with random edges."""
    floor = FLOOR if floor is None else floor
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    g = np.sqrt(g.astype(np.float32) / 255)
    dx, dy = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=1), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=1)
    mag = np.hypot(dx, dy); a = (np.arctan2(dy, dx) % np.pi) / np.pi * BINS - .5
    d = np.abs(a[..., None] - np.arange(BINS)); d = np.minimum(d, BINS - d)              # shared between the two nearest bins
    H = (mag[..., None] * np.maximum(0, 1 - d)).astype(np.float32)
    H = cv2.blur(H.reshape(*g.shape, BINS), (CELL, CELL))
    power = lambda X: cv2.blur((X ** 2).sum(2), (2 * CELL, 2 * CELL))[..., None]
    if floor == 'measure': return float(np.sqrt(power(H)).mean())
    E = power(H); X = np.minimum(H / np.sqrt(E + 1e-12), CLIP); X = X / np.sqrt(power(X) + 1e-12)
    return (X * E / (E + floor ** 2))[CELL // 2::step, CELL // 2::step]


# edge strength at which fading reaches one half: three times what pure camera noise on flat mid-grey ground produces
FLOOR = 3 * outlines((128 + np.random.default_rng(0).normal(0, NOISE_RES, (256, 256))).astype(np.float32), 'measure')
