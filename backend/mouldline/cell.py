"""The paint cell around the control program: belt, sensors, camera, robot, an operator, and faults to inject.

Every 50 ms the plant is moved on, its sensors are read, and the Structured Text program runs one scan on them."""

from functools import lru_cache
from pathlib import Path

import numpy as np

from .plc.st import Machine, StError
from .vision import KINDS, inspect, make_scene

SCAN = 50                                                                 # milliseconds
CAMERA, GUN, EXIT, SPEED, NEAR = 1.0, 3.0, 5.0, 0.5, 0.03                 # metres along the belt, metres a second
SOURCE = (Path(__file__).parent / "plc" / "cell.st").read_text()
STATES = {0: "Stopped", 1: "Starting", 2: "Feed", 3: "Look", 4: "Move", 5: "Paint", 6: "Clear", 9: "Fault"}
ALARMS = {1: "Emergency stop pressed", 2: "Guard door open", 3: "Air pressure lost", 4: "Booth airflow lost", 5: "Robot fault", 6: "Belt ran but no part arrived",
          7: "Camera did not answer", 8: "Robot did not finish in time", 9: "Paint ran out during painting"}
FAULTS = {"estop": "Press the emergency stop", "guard": "Open the guard door", "air": "Lose air pressure", "fan": "Booth fan belt breaks", "robot": "Robot reports a fault",
          "sensor": "Sensor at the gun goes blind", "camera": "Camera stops answering", "paint": "Paint runs out", "exit": "Drying rack is full"}


@lru_cache(maxsize=512)
def picture(seed, kind, defect):
    s = make_scene(seed, kind, defect, turn=12.0)
    try:
        r = inspect(s.image)
        return s.defect, r["verdict"] if r["part"] == kind else "wrong part"
    except ValueError:
        return s.defect, "not recognised"


INPUTS = ("Start", "Stop", "Reset", "EStopOk", "GuardOk", "AirOk", "ExtractOk", "PaintOk", "PartAtCamera", "PartAtGun", "PartAtExit", "ExitClear", "VisionDone",
          "VisionGood", "RobotReady", "RobotDone", "RobotFault")
OUTPUTS = {"Belt": "BOOL", "Camera": "BOOL", "RobotGo": "BOOL", "GunPower": "BOOL", "Fan": "BOOL", "Reject": "BOOL", "Lamp": "INT", "Alarm": "INT", "State": "INT",
           "Good": "INT", "Bad": "INT"}


def fits(plc):
    """An edited program must still have the wires that the cell is connected to."""
    for n in INPUTS:
        if plc.p.kind.get(n) != "input" or plc.p.types[n] != "BOOL":
            raise StError(f"The cell needs the BOOL input {n}.")
    for n, t in OUTPUTS.items():
        if plc.p.kind.get(n) != "output" or plc.p.types[n] != t:
            raise StError(f"The cell needs the {t} output {n}.")


def simulate(seconds=180, kind="foot", paint_time=20.0, faults=(), seed=0, bad_share=0.2, source=SOURCE):
    """Run the cell. `faults` is a list of (start, length, name). Returns frames for replay, events and totals."""
    plc = Machine(source)
    fits(plc)
    r = np.random.default_rng(seed)
    part, count, shot, robot, home, fan = None, 0, None, 0.0, 0.0, 0.0
    out = {n: plc.v[n] for n, k in plc.p.kind.items() if k == "output"}
    frames, events, parts = [], [], []
    press, was, free_since = dict(Start=1.0), None, None
    steps = int(seconds * 1000 / SCAN)
    for k in range(steps):
        t = k * SCAN / 1000
        now = {f for a, d, f in faults if a <= t < a + d}
        # the plant answers to the outputs of the last scan
        if out["Belt"] and part:
            part["at"] += SPEED * SCAN / 1000
        if out["State"] == 2 and part is None:
            count += 1
            part = dict(id=count, at=0.0, seed=int(r.integers(1 << 30)), defect="good" if r.random() > bad_share else None, verdict=None, truth=None, painted=0.0)
        fan = min(3.0, fan + SCAN / 1000) if out["Fan"] and "fan" not in now else max(0.0, fan - SCAN / 1000)
        if out["Camera"] and part and "camera" not in now:
            shot = t if shot is None else shot
            if t - shot >= 0.6 and part["verdict"] is None:
                part["truth"], part["verdict"] = picture(part["seed"], kind, part["defect"])
        else:
            shot = None
        moving = out["RobotGo"] and "robot" not in now
        if moving:
            robot += SCAN / 1000
            if out["GunPower"] and part:
                part["painted"] += SCAN / 1000 / paint_time
        elif not out["RobotGo"]:
            home = 0.0 if robot == 0 else home + SCAN / 1000
            if home >= 1.0:                                                # back at its start pose
                robot = home = 0.0
        # the operator: takes a half-painted part away, presses reset, then start, once the cause is gone
        if out["State"] == 9 and not now & {"estop", "guard", "air", "fan", "robot", "sensor", "camera", "paint"}:
            free_since = t if free_since is None else free_since
            if t - free_since >= 3 and part:
                parts.append(dict(id=part["id"], truth=part["truth"], verdict=part["verdict"], end="taken off by hand", t=t))
                events.append(dict(t=t, text=f"Operator takes part {part['id']} off the belt"))
                part = None
            if t - free_since >= 4:
                press["Reset"] = t
                press["Start"] = t + 1.0
                free_since = None
        here = part["at"] if part else -9.0
        inputs = dict(Start=0 <= t - press.get("Start", 9e9) < 0.3, Stop=False, Reset=0 <= t - press.get("Reset", 9e9) < 0.3,
                      EStopOk="estop" not in now, GuardOk="guard" not in now, AirOk="air" not in now, ExtractOk=fan >= 2.5, PaintOk="paint" not in now,
                      PartAtCamera=abs(here - CAMERA) < NEAR and part["verdict"] is None, PartAtGun=abs(here - GUN) < NEAR and "sensor" not in now, PartAtExit=abs(here - EXIT) < NEAR, ExitClear="exit" not in now,
                      VisionDone=bool(part and part["verdict"]), VisionGood=bool(part and part["verdict"] == "good"),
                      RobotReady=robot == 0 and "robot" not in now, RobotDone=robot >= paint_time, RobotFault="robot" in now)
        before = out
        out = plc.scan(SCAN, **inputs)
        if out["State"] != before["State"]:
            text = STATES.get(out["State"], f"State {out['State']}") + (f": {ALARMS.get(out['Alarm'], 'unknown cause')}" if out["State"] == 9 else "")
            if out["State"] == 4 and part:
                text += f" (camera says {KINDS.get(part['verdict'], part['verdict']).lower()})"
            events.append(dict(t=t, text=text, state=out["State"], alarm=out["Alarm"]))
        if part and before["State"] in (4, 6) and out["State"] == 2:
            parts.append(dict(id=part["id"], truth=part["truth"], verdict=part["verdict"], end="painted" if before["State"] == 6 else "rejected", t=t, painted=round(part["painted"], 3)))
            part = None
        if k % 2 == 0 or out["State"] != before["State"]:
            frames.append(dict(t=round(t, 2), part=None if part is None else [part["id"], round(part["at"], 3), round(part["painted"], 3), part["verdict"]],
                               robot=round(min(robot / paint_time, 1), 4), io=[int(x) for x in inputs.values()], out=[int(x) for x in out.values()]))
        was = out["State"]
    busy = sum(f["out"][list(out).index("State")] not in (0, 9) for f in frames) / len(frames)
    return dict(frames=frames, events=events, parts=parts, inputs=list(inputs), outputs=list(out), good=out["Good"], bad=out["Bad"], running=busy, last=was)
