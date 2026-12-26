"""Rules the control program must never break, tried against long stretches of random inputs.

Random trials can find a broken rule. They cannot prove that none exists."""

import numpy as np

from .cell import INPUTS, SCAN, fits
from .plc.st import Machine

RULES = {
    "trip": "Nothing moves while the emergency stop is pressed or a guard is open",
    "restart": "After a trip nothing moves until someone presses start again",
    "latch": "An alarm stays until someone presses reset",
    "together": "The belt never moves while the robot paints",
    "camera": "The belt stands still while the camera looks",
    "gun": "The gun sprays only with airflow, air pressure and paint, and only while the robot runs",
    "fan": "The booth fan is on whenever the gun is",
    "bad": "A part the camera refused is never painted",
}
HEALTHY = {"EStopOk", "GuardOk", "AirOk", "ExtractOk", "PaintOk", "ExitClear", "RobotReady", "VisionGood"}
RARE = {"Stop", "RobotFault"}


def random_inputs(scans, seed):
    """Inputs that hold for a while and are mostly healthy, so that long normal runs and all sorts of trouble both occur."""
    r = np.random.default_rng(seed)
    X = np.empty((scans, len(INPUTS)), bool)
    for j, n in enumerate(INPUTS):
        k = 0
        while k < scans:
            on = r.random() < 0.5
            mean = 900 if n in HEALTHY and on else 25 if n in HEALTHY else 6 if n in RARE and on else 900 if n in RARE else 25
            length = 1 + int(r.exponential(mean))
            X[k:k + length, j] = on
            k += length
    return X


def check(source, scans=20000, seed=11):
    m = Machine(source)
    fits(m)
    broken, tripped, before, last_good = {}, False, None, None
    was_start = False
    states = set()
    for k, row in enumerate(random_inputs(scans, seed)):
        i = dict(zip(INPUTS, row.tolist(), strict=True))
        alarm = m.v["Alarm"]
        o = m.scan(SCAN, **i)
        states.add(o["State"])
        moves = o["Belt"] or o["RobotGo"] or o["GunPower"]
        stop = not i["EStopOk"] or not i["GuardOk"]
        if stop and before and before["State"] != 0:
            tripped = True
        if i["Start"] and not was_start and not stop:
            tripped = False
        was_start = i["Start"]
        if o["State"] == 4 and before and before["State"] == 3:
            last_good = i["VisionGood"]
        bad = dict(trip=stop and moves, restart=tripped and moves, latch=alarm != 0 and o["Alarm"] != alarm and not i["Reset"], together=o["Belt"] and o["RobotGo"],
                   camera=o["Belt"] and o["Camera"], gun=o["GunPower"] and not (i["ExtractOk"] and i["AirOk"] and i["PaintOk"] and o["RobotGo"]),
                   fan=o["GunPower"] and not o["Fan"], bad=o["GunPower"] and last_good is False)
        for r, b in bad.items():
            if b and r not in broken:
                broken[r] = dict(scan=k, t=k * SCAN / 1000, line=max(m.lines), inputs={n: v for n, v in i.items() if v != (n in HEALTHY)}, outputs=o)
        before = o
    return dict(scans=scans, hours=scans * SCAN / 3.6e6, seen=sorted(states), rules=[dict(id=r, text=t, broken=broken.get(r)) for r, t in RULES.items()])
