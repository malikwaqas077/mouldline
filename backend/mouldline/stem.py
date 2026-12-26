"""Cutting off a stem that the camera found: can the arm do it, from which side, and how long does it take?

The same arm holds a cutter in place of the gun. Cutting force is not modelled. A test cut on a real part has to give that."""

import numpy as np

from .robot import SPEED, STATION, Robot

ABOVE, BESIDE, STUB = 0.10, 0.045, 0.002                       # metres: safe height, start of the cut, plastic left standing
CUT, SHARE, BLEND = 0.05, 0.6, 0.25                            # cutting speed in m/s, share of joint speed used, seconds lost at each corner


def plan(part, pose, x, y):
    """`pose` is how the part lies, `x, y` where the stem stands on the belt. The camera picture is centred on the station."""
    top = float(part.box[2])
    robot = Robot(part.box, pose[2], pose[:2])
    tries = []
    for deg in range(0, 360, 45):
        d = np.array([np.cos(np.radians(deg)), np.sin(np.radians(deg)), 0])
        foot = np.array([x, y, top + STUB]) + STATION
        key = [foot - d * BESIDE + [0, 0, ABOVE], foot - d * BESIDE, foot + d * BESIDE, foot + d * BESIDE + [0, 0, ABOVE]]
        pts = np.concatenate([np.linspace(a, b, 12) for a, b in zip(key[:-1], key[1:], strict=True)])
        q, why = robot.follow(pts, np.tile([0, 0, -1.0], (len(pts), 1)), least=CLEARED)
        if q is None or why:
            continue
        leg = [float((np.abs(np.diff(q[k:k + 12], axis=0)).sum(0) / (SHARE * SPEED)).max()) for k in (0, 12, 24)]
        seconds = leg[0] + max(leg[1], 2 * BESIDE / CUT) + leg[2] + 3 * BLEND
        tries.append((seconds, deg))
    if not tries:
        return dict(ok=False, why="The arm cannot reach this stem from any side without touching something.")
    s, deg = min(tries)
    return dict(ok=True, seconds=s, side=deg, sides=len(tries), stub_mm=STUB * 1000)


def CLEARED(names):
    """The cutter itself has to come close to the part. Everything else on the arm must stay clear."""
    return [n for n in names if not ("gun" in n and "part" in n)]
