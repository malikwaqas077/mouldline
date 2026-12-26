"""Finding a part on the belt and checking it, from a height picture taken by a 3D camera above.

No training data is needed. The expected height picture comes from the part's drawing, the program finds where the part lies by lining
the two up, and whatever still differs is a defect. A new product needs only its drawing. The pictures here are simulated.
"""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy import ndimage
from scipy.optimize import least_squares

from .parts import PARTS

PX = 0.003                                        # metres per pixel
SHAPE = (300, 220)                                # rows run along the belt (y), columns across it (x)
KINDS = {"good": "Good", "short": "Short shot", "flash": "Flash", "stem": "Stem left on", "dent": "Sink or dent"}


def height_map(mesh, px=PX, pad=10):
    """Height of the top surface over a grid, by filling triangles. Returns the picture and its centre in pixels."""
    v = mesh.vertices
    half = np.ceil(np.abs(v[:, :2]).max(0) / px).astype(int) + pad
    H = np.zeros((2 * half[1] + 1, 2 * half[0] + 1))
    for tri in v[mesh.faces]:
        p = tri[:, :2] / px + half
        lo, hi = np.floor(p.min(0)).astype(int), np.ceil(p.max(0)).astype(int) + 1
        x, y = np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1]))
        a, b, c = p
        det = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(det) < 1e-9:
            continue
        u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / det
        w = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / det
        inside = (u >= -1e-6) & (w >= -1e-6) & (u + w <= 1 + 1e-6)
        z = u * tri[0, 2] + w * tri[1, 2] + (1 - u - w) * tri[2, 2]
        part = H[lo[1]:hi[1], lo[0]:hi[0]]
        part[inside] = np.maximum(part[inside], z[inside])
    return H, half[::-1].astype(float)


@lru_cache
def template(kind):
    return height_map(PARTS[kind].mesh)


def look(T, centre, x, y, yaw, xs, ys):
    """Height the drawing predicts at belt positions xs, ys when the part lies at x, y, yaw."""
    c, s = np.cos(yaw), np.sin(yaw)
    dx, dy = xs - x, ys - y
    return ndimage.map_coordinates(T, [(-s * dx + c * dy) / PX + centre[0], (c * dx + s * dy) / PX + centre[1]], order=1, cval=0.0)


def grid(shape=SHAPE):
    r, c = np.mgrid[:shape[0], :shape[1]]
    return (c - (shape[1] - 1) / 2) * PX, (r - (shape[0] - 1) / 2) * PX


@dataclass
class Scene:
    kind: str
    pose: tuple
    defect: str
    size: float                                   # how large the defect is, millimetres
    where: tuple                                  # position of the defect on the belt
    image: np.ndarray                             # heights in metres, nan where the camera saw nothing


def make_scene(seed, kind=None, defect=None, noise=0.0010, size=None, turn=180.0) -> Scene:
    """A simulated camera picture: random pose, camera noise, missing pixels at steep edges, uneven belt, and maybe one defect."""
    r = np.random.default_rng(seed)
    kind = kind or r.choice(list(PARTS))
    defect = defect or r.choice(list(KINDS), p=[0.4, 0.15, 0.15, 0.15, 0.15])
    T, centre = template(kind)
    T = T.copy()
    lx, ly = PARTS[kind].box[:2]
    r_, c_ = np.mgrid[:T.shape[0], :T.shape[1]]
    X, Y = (c_ - centre[1]) * PX, (r_ - centre[0]) * PX
    solid = T > 0
    spot = (0.0, 0.0)
    if defect == "short":                         # the plastic did not reach a corner or an end
        size = size or r.uniform(15, 70)
        sx, sy = r.choice([-1, 1], 2)
        edge = sx * X / lx + sy * Y / ly
        reach = np.sort(edge[solid])[-max(1, int((size / 1000) ** 2 / PX ** 2)):].min()
        lost = solid & (edge > reach)
        T[lost] = 0
        spot = X[lost].mean(), Y[lost].mean()
    elif defect == "flash":                       # a thin sheet squeezed out along one edge
        size = size or r.uniform(6, 25)
        side = r.choice([-1, 1])
        a = r.uniform(-0.3, 0.1) * ly
        far = ndimage.distance_transform_edt(~solid) * PX
        skin = ~solid & (far <= size / 1000) & (side * X > 0) & (a < Y) & (a + r.uniform(0.2, 0.4) * ly > Y)
        T[skin] = r.uniform(0.003, 0.006)
        spot = (X[skin].mean(), Y[skin].mean()) if skin.any() else spot
    elif defect == "stem":                        # the runner is still attached on top
        size = size or r.uniform(12, 60)
        spot = r.uniform(-0.12, 0.12) * lx, r.uniform(-0.15, 0.15) * ly
        d = np.hypot(X - spot[0], Y - spot[1])
        T[d < 0.007] += size / 1000
    elif defect == "dent":
        size = size or r.uniform(3, 12)
        spot = r.uniform(-0.2, 0.2) * lx, r.uniform(-0.25, 0.25) * ly
        d = np.hypot(X - spot[0], Y - spot[1])
        T = np.where(solid, np.maximum(T - size / 1000 * np.exp(-(d / 0.018) ** 2), 0.001), T)
    else:
        size = 0.0
    pose = (r.uniform(-0.04, 0.04), r.uniform(-0.06, 0.06), np.radians(r.uniform(-turn, turn)))
    xs, ys = grid()
    H = look(T, centre, *pose, xs, ys)
    steep = np.hypot(*np.gradient(H)) / PX
    H = H + r.uniform(-0.002, 0.002) * xs / 0.3 + r.uniform(-0.002, 0.002) * ys / 0.4        # the camera is not quite level
    H = H + r.normal(0, noise, H.shape)
    H[r.random(H.shape) < np.clip(0.02 + 0.25 * (steep > 1.2), 0, 1)] = np.nan
    c, s = np.cos(pose[2]), np.sin(pose[2])
    where = (pose[0] + c * spot[0] - s * spot[1], pose[1] + s * spot[0] + c * spot[1])
    return Scene(str(kind), pose, str(defect), float(size), where, H)


FOLD = {"foot": 2, "block": 2, "ramp": 2, "base": 4}                       # turns that leave the drawing unchanged
LEAST = dict(stem=0.007, flash=0.0018, short=0.012, dent=0.0022)           # height differences that count, metres
AREA = dict(stem=5, flash=30, short=12, dent=18)                           # and the fewest pixels


def level(H):
    """Fill the gaps, then take out the tilt of the belt."""
    miss = np.isnan(H)
    if miss.mean() > 0.6:
        raise ValueError("The camera saw too little of the belt.")
    near = ndimage.distance_transform_edt(miss, return_distances=False, return_indices=True)
    F = ndimage.median_filter(H[tuple(near)], 3)
    xs, ys = grid(H.shape)
    belt = F < 0.008
    for _ in range(3):
        if belt.sum() < 500:
            raise ValueError("The camera sees no empty belt around the part.")
        A = np.c_[np.ones(belt.sum()), xs[belt], ys[belt]]
        k = np.linalg.lstsq(A, F[belt], rcond=None)[0]
        G = F - (k[0] + k[1] * xs + k[2] * ys)
        belt = np.abs(G) < 0.0025
    return G


def locate(G):
    """Which product it is and how it lies: try every drawing at many angles, then refine the best fits."""
    xs, ys = grid(G.shape)
    mask = ndimage.binary_opening(G > 0.008, iterations=2)
    lab, n = ndimage.label(mask)
    if not n:
        raise ValueError("There is no part under the camera.")
    size = np.bincount(lab.ravel())[1:]
    mask = lab == 1 + size.argmax()
    if mask.sum() * PX ** 2 < 0.01:
        raise ValueError("What is under the camera is too small to be one of the parts.")
    x0, y0 = xs[mask].mean(), ys[mask].mean()
    sub = (slice(None, None, 4), slice(None, None, 4))
    gx, gy, g = xs[sub].ravel(), ys[sub].ravel(), G[sub].ravel()
    tries = []
    for kind in PARTS:
        T, c = template(kind)
        for a in np.arange(0, 2 * np.pi / FOLD[kind], np.radians(10)):
            e = np.abs(look(T, c, x0, y0, a, gx, gy) - g)
            tries.append((np.minimum(e, 0.03).mean(), kind, a))
    tries.sort()
    best = None
    seen = {}
    for _, kind, a in tries[:8]:
        if seen.get(kind, 0) >= 3:
            continue
        seen[kind] = seen.get(kind, 0) + 1
        T, c = template(kind)
        r = least_squares(lambda p, T=T, c=c: look(T, c, p[0], p[1], p[2] / 0.3, gx, gy) - g, [x0, y0, a * 0.3], loss="cauchy", f_scale=0.003, max_nfev=25,
                          diff_step=1e-3, x_scale=0.01)
        e = float(np.minimum(np.abs(r.fun), 0.03).mean())
        if best is None or e < best[0]:
            best = (e, kind, (float(r.x[0]), float(r.x[1]), float(r.x[2] / 0.3)))
    return best[1], best[2], best[0]


def inspect(H):
    """Everything the camera step tells the controller: product, position, and the defect if there is one."""
    G = level(np.asarray(H, float))
    kind, pose, fit = locate(G)
    if fit > 0.004:
        raise ValueError("This does not look like any of the parts.")
    xs, ys = grid(G.shape)
    want = look(*template(kind), *pose, xs, ys)
    diff = G - want
    on = want > 0.004
    inner = ndimage.binary_erosion(on, iterations=3)
    steep = ndimage.binary_dilation(np.hypot(*np.gradient(want)) / PX > 1.0, iterations=2)       # a 3D camera loses steep faces
    outer = ~ndimage.binary_dilation(want > 0.0005, iterations=1)
    smooth = ndimage.gaussian_filter(diff, 1.0)
    wide = ndimage.gaussian_filter(diff, 2.5)
    near = ndimage.binary_dilation(on, iterations=14)
    marks = dict(stem=inner & (smooth > LEAST["stem"]), short=ndimage.binary_erosion(on) & (G < 0.006) & (smooth < -LEAST["short"]),
                 flash=outer & near & (smooth > LEAST["flash"]), dent=inner & ~steep & (wide < -LEAST["dent"]))
    found = []
    for name, m in marks.items():
        lab, n = ndimage.label(m, np.ones((3, 3)))
        if not n:
            continue
        size = np.bincount(lab.ravel())[1:]
        k = size.argmax()
        if size[k] >= AREA[name]:
            b = lab == k + 1
            found.append(dict(kind=name, area_mm2=float(size[k] * PX ** 2 * 1e6), height_mm=float(1000 * diff[b][np.abs(diff[b]).argmax()]),
                              x=float(xs[b].mean()), y=float(ys[b].mean()), score=float(size[k] / AREA[name])))
    order = ["stem", "short", "flash", "dent"]
    found.sort(key=lambda f: order.index(f["kind"]))
    return dict(part=kind, pose=pose, fit_mm=fit * 1000, defects=found, verdict=found[0]["kind"] if found else "good", residual=diff)


def yaw_error(kind, a, b):
    f = 2 * np.pi / FOLD[kind]
    return abs((a - b + f / 2) % f - f / 2)
