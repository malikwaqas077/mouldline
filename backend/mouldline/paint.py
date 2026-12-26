"""Spray painting: where the paint lands, and how fast the gun should move.

Spray model: a round fan whose paint is densest in the middle (beta profile, as in Balkan and Arikan 1999). The film on a tilted or
nearer surface follows from geometry. With the gun path fixed, film thickness is linear in the time spent on each piece of path, so
the least paint that still covers the part is a linear programme. It has one best answer, and the solver finds it.
"""

from dataclasses import dataclass

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import bmat, csr_matrix, eye


@dataclass(frozen=True)
class Spray:
    flow: float = 4.0                # wet paint, millilitres a second
    solids: float = 0.45             # share of the volume that stays when dry
    cling: float = 0.70              # share of the aimed paint that reaches the surface and stays
    angle: float = 32.0              # full fan angle, degrees
    beta: float = 2.3                # higher means more paint in the middle
    reach: float = 0.20              # nozzle to surface, metres


@dataclass(frozen=True)
class Limits:
    low: float = 40.0                # thinnest dry film allowed, micrometres
    high: float = 120.0              # thickest, above which paint runs
    fastest: float = 0.6             # gun speed, metres a second
    slowest: float = 0.08


STEP = 0.02                          # length of one piece of path


def rate(points, normals, gun, axis, s: Spray):
    """Dry film growth in micrometres a second at each surface point, for each gun pose. Shape (points, poses)."""
    d = points[:, None] - gun[None]
    h = np.einsum("pgk,gk->pg", d, axis)
    away = np.linalg.norm(d, axis=2)
    rho = np.sqrt(np.maximum(away ** 2 - h ** 2, 0))
    R = np.maximum(h, 1e-6) * np.tan(np.radians(s.angle / 2))
    x = np.minimum(rho / R, 1)
    on_plane = s.beta / np.pi / R ** 2 * (1 - x ** 2) ** (s.beta - 1)                       # share of the paint per square metre
    faces = -np.einsum("pgk,pk->pg", d, normals) / away                                    # cosine between surface and spray
    straight = h / away
    ok = (h > 0.03) & (h < 0.6) & (faces > 0.05) & (x < 1)
    return np.where(ok, on_plane * faces / straight, 0) * s.flow * 1e-6 * s.solids * s.cling * 1e6


def plan_path(mesh, s: Spray, spacing=0.055, over=0.0, tilt=50.0):
    """Passes over the top, then one round of the sides with the gun leaning inwards. Returns pieces of path in the part's frame."""
    lo, hi = mesh.bounds
    half = s.reach * np.tan(np.radians(s.angle / 2))
    passes = []
    top = hi[2] + s.reach
    n = max(1, int(np.ceil((hi[0] - lo[0]) / spacing)))
    xs = np.linspace(lo[0], hi[0], n + 1)
    for k, x in enumerate(xs):
        y = np.arange(lo[1] - over, hi[1] + over + STEP / 2, STEP)
        P = np.c_[np.full_like(y, x), y, np.full_like(y, top)]
        passes.append(((P if k % 2 == 0 else P[::-1]), np.tile([0, 0, -1.0], (len(y), 1))))
    a = np.radians(tilt)
    mid = (hi[2]) * 0.45
    corners = [(hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1]), (lo[0], lo[1])]
    if len(xs) % 2:                                                                        # finish next to where the sides begin
        corners = corners[1:] + corners[:1]
    for k in range(4):
        p, q = np.array(corners[k]), np.array(corners[(k + 1) % 4])
        along = (q - p) / np.linalg.norm(q - p)
        out = np.array([along[1], -along[0]])
        if out @ (p + q) < 0:
            out = -out
        t = np.arange(-over, np.linalg.norm(q - p) + over + STEP / 2, STEP)
        w = np.clip(np.minimum(t, t[-1] - t) / half, 0, 1)                                  # turn the gun smoothly at the corners
        axis = np.tile(np.r_[-out * np.sin(a), -np.cos(a)], (len(t), 1))
        inward = np.where((t < t[-1] / 2)[:, None], along, -along)
        axis[:, :2] += 0.35 * (1 - w)[:, None] * inward
        axis /= np.linalg.norm(axis, axis=1)[:, None]
        surf = np.c_[p + t[:, None] * along, np.full(len(t), mid)]
        passes.append((surf - axis * s.reach, axis))
    P, A, run = [], [], []
    for k, (p, ax) in enumerate(passes):
        P.append(p)
        A.append(ax)
        run += [k] * len(p)
    return np.concatenate(P), np.concatenate(A), np.array(run)


def wanted(points, normals, height):
    """Paint everything a person sees from above: tops and sides, but not the underside or the bottom 8 mm by the belt."""
    return (normals[:, 2] > -0.2) & (points[:, 2] > min(0.008, height * 0.1))


def cover(F, t, lim: Limits, need):
    """Stretch the times, if needed, until `need` of the surface has enough paint."""
    f = np.quantile(F @ t, 1 - need) / lim.low
    return t / f if f < 1 else t


def one_speed(F, lim: Limits, need=0.98):
    """One taught speed for the whole job: the fastest that still covers `need` of the surface."""
    t = np.ones(F.shape[1])
    return t * lim.low / max(np.quantile(F @ t, 1 - need), 1e-9)


def least_paint(F, lim: Limits, run, floor=None, need=0.98, smooth=0.25, per_pass=False):
    """Time on each piece of path that uses the least paint and keeps the film inside the limits.

    `floor` is the least time each piece may take, from the robot's joint speeds. `per_pass` allows one speed per straight pass only.
    A few points in awkward corners may miss the limits, at a price, so that they cannot force the whole part to be flooded.
    Neighbouring pieces may differ in time only by a factor, because a real arm cannot change speed at once."""
    n, m = F.shape
    least = np.full(m, STEP / lim.fastest) if floor is None else np.maximum(floor, STEP / lim.fastest)
    most = np.maximum(STEP / lim.slowest, least)
    if per_pass:
        k = run.max() + 1
        S = csr_matrix((np.ones(m), (np.arange(m), run)), shape=(m, k))
        least, most = np.array([least[run == j].max() for j in range(k)]), np.array([most[run == j].max() for j in range(k)])
    else:
        S = eye(m, format="csr")
    A, count = csr_matrix(F) @ S / lim.low, np.asarray(S.sum(0)).ravel()
    k = len(count)
    price = 60.0 / n * m * STEP / lim.fastest
    rows = [[-A, -eye(n), None], [A, None, -eye(n)]]
    h = [np.full(n, -1.0), np.full(n, lim.high / lim.low)]
    if not per_pass:
        same = np.flatnonzero(run[1:] == run[:-1])
        r, o = np.arange(len(same)), np.ones(len(same))
        for a, b in ((same, same + 1), (same + 1, same)):
            rows.append([csr_matrix((np.r_[o, -(1 + smooth) * o], (np.r_[r, r], np.r_[a, b])), shape=(len(same), k)), None, None])
            h.append(np.zeros(len(same)))
    r = linprog(np.r_[count, np.full(2 * n, price)], A_ub=bmat(rows, format="csr"), b_ub=np.concatenate(h),
                bounds=list(zip(least, most, strict=True)) + [(0, None)] * (2 * n), method="highs")
    if r.status != 0:
        raise ValueError("No gun speed inside the limits covers this part.")
    return cover(F, S @ r.x[:k], lim, need)


def score(film, lim: Limits):
    return dict(covered=float(np.mean(film >= lim.low * 0.98)), over=float(np.mean(film > lim.high * 1.02)), mean=float(film.mean()),
                p5=float(np.quantile(film, 0.05)), p95=float(np.quantile(film, 0.95)), spread=float(film.std() / film.mean()))
