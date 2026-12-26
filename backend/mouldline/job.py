"""One paint job from start to finish: path, robot motion, gun speed, then the film the simulated arm really leaves."""

from dataclasses import dataclass, replace

import numpy as np

from .paint import STEP, Limits, Spray, least_paint, one_speed, plan_path, rate, score, wanted
from .parts import samples
from .robot import SPEED, STATION, Robot

SHARE = 0.85                      # share of the joint speed limit the plan may use
MARGIN = 1.05                     # plan for slightly more than the thinnest film, because the real motion rounds corners
ACC = 12.0                        # joint acceleration in the gun-off moves, rad/s2
METHODS = {"one": "One speed for the whole job", "pass": "One speed per pass", "best": "Speed planned along the path"}


class Unreachable(ValueError):
    pass


@dataclass
class Motion:
    t: np.ndarray                 # times
    q: np.ndarray                 # joints
    on: np.ndarray                # gun open
    gun_time: float


def join(q0, v0, q1, v1):
    """A smooth gun-off move between passes that starts and ends at the passes' own speeds."""
    T = max(0.15, float((np.abs(q1 - q0) / (SHARE * SPEED)).max()))
    s = np.linspace(0, 1, 25)[:, None]
    while True:
        q = (2 * s ** 3 - 3 * s ** 2 + 1) * q0 + (s ** 3 - 2 * s ** 2 + s) * T * v0 + (-2 * s ** 3 + 3 * s ** 2) * q1 + (s ** 3 - s ** 2) * T * v1
        v = np.abs(np.diff(q, axis=0)) / (T / 24)
        a = np.abs(np.diff(q, 2, axis=0)) / (T / 24) ** 2
        if (v <= SHARE * SPEED).all() and a.max() <= ACC or T > 4:
            return T * s[1:-1, 0], q[1:-1], T
        T *= 1.08


def timed(q, dwell, run) -> Motion:
    """Turn joint positions and time per piece into one timed motion with gun-off moves between passes."""
    t, Q, on, clock, last = [], [], [], 0.0, None
    for k in range(run.max() + 1):
        i = np.flatnonzero(run == k)
        gap = (dwell[i][1:] + dwell[i][:-1]) / 2
        at = np.r_[0, np.cumsum(gap)]
        v0, v1 = (q[i[1]] - q[i[0]]) / gap[0], (q[i[-1]] - q[i[-2]]) / gap[-1]
        if last is not None:
            tt, qq, T = join(last[0], last[1], q[i[0]], v0)
            t.append(clock + tt)
            Q.append(qq)
            on.append(np.zeros(len(tt), bool))
            clock += T
        t.append(clock + at)
        Q.append(q[i])
        on.append(np.ones(len(i), bool))
        clock += at[-1]
        last = (q[i[-1]], v1)
    return Motion(np.concatenate(t), np.concatenate(Q), np.concatenate(on), float(dwell.sum()))


class Job:
    """Everything that does not depend on the gun speed is worked out once."""

    def __init__(self, mesh, spray=None, lim=None, count=1800, spacing=0.055, yaw=0.0, shift=(0.0, 0.0)):
        spray, lim = spray or Spray(), lim or Limits()
        self.spray, self.lim, self.mesh = spray, lim, mesh
        self.p, self.n, self.area = samples(mesh, count)
        self.keep = wanted(self.p, self.n, mesh.extents[2])
        self.gun, self.axis, self.run = plan_path(mesh, spray, spacing)
        c, s = np.cos(yaw), np.sin(yaw)
        self.turn, self.shift = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]), np.array([*shift, 0.0])      # how the part lies on the belt
        self.robot = Robot(mesh.extents, yaw, shift)
        self.q, why = self.robot.follow(self.gun @ self.turn.T + self.shift + STATION, self.axis @ self.turn.T)
        if self.q is None or why:
            raise Unreachable(why)
        self.F = rate(self.p, self.n, self.gun, self.axis, spray)
        dq = np.abs(np.diff(self.q, axis=0)) / (SHARE * SPEED)
        same = self.run[1:] == self.run[:-1]
        need = np.where(same, dq.max(1), 0)
        self.floor = np.maximum(np.r_[need, 0], np.r_[0, need])

    def dwell(self, method):
        """Time on each piece of path. All three methods aim at the same coverage with the same margin, so that they compare fairly."""
        F, aim = self.F[self.keep], replace(self.lim, low=self.lim.low * MARGIN)
        if method == "best":
            return least_paint(F, aim, self.run, self.floor)
        t = one_speed(F, aim) if method == "one" else least_paint(F, aim, self.run, per_pass=True)
        floor = np.maximum(self.floor, STEP / self.lim.fastest)
        for _ in range(4):                                                # where the arm has to slow down, the rest can go faster
            t = t * aim.low / np.quantile(F @ np.maximum(t, floor), 0.02)
        return np.maximum(t, floor)

    def result(self, method, simulate=True):
        dwell = self.dwell(method)
        film = self.F @ dwell
        mo = timed(self.q, dwell, self.run)
        out = dict(method=method, name=METHODS[method], film=film, motion=mo, **self.numbers(film, mo.gun_time), cycle=float(mo.t[-1]))
        out["speed"] = STEP / dwell
        out["touch"] = next((h for h in (self.robot.touching(x) for x in mo.q[~mo.on][::4]) if h), None)
        if simulate:
            out |= self.simulate(mo)
        return out

    def numbers(self, film, seconds):
        wet = seconds * self.spray.flow
        landed = film.sum() * self.area * 1e-6 * 1e6                                # dry millilitres on the part
        return dict(score=score(film[self.keep], self.lim), paint_ml=wet, on_part=landed / (wet * self.spray.solids))

    def simulate(self, mo):
        """Play the motion on the simulated arm and spray from where the nozzle really was."""
        T, got, tau, want = self.robot.play(mo.t, mo.q)
        cells = np.searchsorted(mo.t, T, side="right") - 1
        on = mo.on[np.clip(cells, 0, len(mo.on) - 1)] & mo.on[np.clip(cells + 1, 0, len(mo.on) - 1)]
        every = 5
        pose = [self.robot.nozzle(x) for x in got[::every]]
        world = np.array([p for p, _ in pose])
        P, A = (world - STATION - self.shift) @ self.turn, np.array([a for _, a in pose]) @ self.turn
        use = on[::every]
        film = rate(self.p, self.n, P[use], A[use], self.spray).sum(1) * every * (T[1] - T[0])
        aim = np.array([self.robot.nozzle(x)[0] for x in want[::every]])
        return dict(sim=dict(score=score(film[self.keep], self.lim), film=film, t=T, q=got, on=on, nozzle=world,
                             error_mm=float(1000 * np.linalg.norm(world - aim, axis=1)[use].max()),
                             torque=(np.abs(tau).max(0) / np.array([330, 330, 150, 56, 56, 56])).tolist(),
                             speed=(np.abs(np.gradient(got, T, axis=0)).max(0) / SPEED).tolist()))

    def missed(self, dwell, yaw, shift):
        """Film if the part lies turned and shifted but the robot still paints where it was taught."""
        c, s = np.cos(yaw), np.sin(yaw)
        R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        gun, axis = (self.gun - np.array([*shift, 0.0])) @ R, self.axis @ R
        return rate(self.p, self.n, gun, axis, self.spray) @ dwell
