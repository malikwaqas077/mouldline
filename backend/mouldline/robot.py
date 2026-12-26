"""The paint robot: a UR10e with a spray gun, modelled in MuJoCo.

World frame, metres: the belt surface is z = 0 and runs along y. The robot stands beside it at the origin, on a plinth.
The model is DeepMind's MuJoCo Menagerie UR10e (BSD-3) without its picture meshes. Speed limits are from the UR10e data sheet.
"""

import copy
from functools import lru_cache
from pathlib import Path

import mujoco
import numpy as np

DATA = Path(__file__).parent / "data"
PLINTH = 0.15                                                   # robot base above the belt
STATION = np.array([0.80, 0.0, 0.0])                            # where a part stops to be painted, chosen by scripts/choose_layout.py
SPEED = np.radians([120, 120, 180, 180, 180, 180])              # data sheet, joint speed limits
TORQUE = np.array([330, 330, 150, 56, 56, 56.0])
HOME = np.array([3.14, -1.9, 2.0, -1.7, -1.57, 0.0])
GUN_TILT = np.radians(75)                                       # nozzle against the flange axis
CLEAR = 0.02                                                    # least distance to anything solid


def model_xml(box=(0.25, 0.6, 0.12), yaw=0.0, shift=(0.0, 0.0)) -> str:
    """The robot, its gun, the belt and a box around the part."""
    s = (DATA / "ur10e_core.xml").read_text()
    c, t = np.cos(GUN_TILT / 2), np.sin(GUN_TILT / 2)
    gun = (f'<body name="gun" pos="0 0 0.06" quat="{c} 0 {t} 0"><geom name="gun_body" type="capsule" fromto="0 0 0 0 0 0.10" size="0.03" mass="0.9"/>'
           '<geom name="gun_mount" type="capsule" fromto="0 0 -0.03 0 0 0" size="0.03" mass="0.3"/><site name="nozzle" pos="0 0 0.13"/></body>')
    site = '<site name="attachment_site" pos="0 0.1 0" quat="-1 1 0 0"/>'
    assert site in s
    s = s.replace(site, site + f'<body name="tool" pos="0 0.1 0" quat="-1 1 0 0">{gun}</body>')
    s = s.replace('<body name="base" quat="0 0 0 -1"', f'<body name="base" pos="0 0 {PLINTH}" quat="0 0 0 -1"')
    hx, hy, hz = np.array(box) / 2
    world = (f'<geom name="belt" type="box" pos="{STATION[0]} 0 -0.05" size="0.36 1.6 0.05"/>'
             f'<geom name="plinth" type="box" pos="0 0 {PLINTH / 2 - 0.25}" size="0.12 0.12 {PLINTH / 2 + 0.25 - 0.005}"/>'
             f'<geom name="part" type="box" pos="{STATION[0] + shift[0]} {STATION[1] + shift[1]} {hz}" size="{hx} {hy} {hz}" quat="{np.cos(yaw / 2)} 0 0 {np.sin(yaw / 2)}"/>')
    return s.replace("<worldbody>", "<worldbody>" + world, 1)


class Robot:
    def __init__(self, box=(0.25, 0.6, 0.12), yaw=0.0, shift=(0.0, 0.0)):
        self.m = mujoco.MjModel.from_xml_string(model_xml(box, yaw, shift))
        self.d = mujoco.MjData(self.m)
        self.site = self.m.site("nozzle").id
        self.solid = [self.m.geom(n).id for n in ("belt", "part")]
        self.plinth = self.m.geom("plinth").id
        self.body_of = self.m.geom_bodyid
        self.m.geom_margin[:] = CLEAR / 2
        self.m.geom_gap[:] = 0

    def nozzle(self, q):
        """Nozzle position and spray direction."""
        self.d.qpos[:] = q
        mujoco.mj_kinematics(self.m, self.d)
        return self.d.site_xpos[self.site].copy(), self.d.site_xmat[self.site].reshape(3, 3)[:, 2].copy()

    def solve(self, target, axis, q0, steps=60, tol=(5e-4, 2e-3)):
        """Joint angles that put the nozzle at `target` pointing along `axis`. Turning about the axis is left free, because a round
        spray does not care, and that freedom keeps the arm near `q0`."""
        q, axis = np.array(q0, float), axis / np.linalg.norm(axis)
        jp, jr = np.zeros((3, 6)), np.zeros((3, 6))
        for _ in range(steps):
            self.d.qpos[:] = q
            mujoco.mj_kinematics(self.m, self.d)
            mujoco.mj_comPos(self.m, self.d)
            p, z = self.d.site_xpos[self.site], self.d.site_xmat[self.site].reshape(3, 3)[:, 2]
            ep, ea = target - p, np.cross(z, axis)
            if z @ axis < 0 and np.linalg.norm(ea) < 1e-3:
                ea = np.array([1.0, 0, 0])
            if np.linalg.norm(ep) < tol[0] and np.linalg.norm(ea) < tol[1] and z @ axis > 0:
                return q, True
            mujoco.mj_jacSite(self.m, self.d, jp, jr, self.site)
            off = np.eye(3) - np.outer(z, z)                              # rotation about the spray axis does not count
            J, e = np.vstack([jp, 0.3 * off @ jr]), np.r_[ep, 0.3 * ea]
            dq = J.T @ np.linalg.solve(J @ J.T + 1e-5 * np.eye(6), e)
            q += np.clip(dq, -0.25, 0.25)
        return q, False

    def touching(self, q) -> list[str]:
        """Pairs closer than the clearance, leaving out neighbours that are always close."""
        self.d.qpos[:] = q
        mujoco.mj_kinematics(self.m, self.d)
        mujoco.mj_comPos(self.m, self.d)
        mujoco.mj_collision(self.m, self.d)
        out = []
        for k in range(self.d.ncon):
            a, b = self.d.contact[k].geom1, self.d.contact[k].geom2
            ba, bb = self.body_of[a], self.body_of[b]
            if abs(ba - bb) <= 2 and 0 not in (ba, bb) or self.plinth in (a, b) and max(ba, bb) <= 3:
                continue
            out.append(f"{self.m.geom(a).name or self.m.body(ba).name} and {self.m.geom(b).name or self.m.body(bb).name}")
        return out

    def starts(self, target, axis, most=10, least=list):
        """Clear postures that reach the first pose, found from fixed random guesses, with the elbow up first."""
        r, out = np.random.default_rng(7), []
        guesses = [HOME] + [HOME + r.uniform(-1, 1, 6) * [0.9, 0.8, 0.9, 1.6, 1.6, 3.0] for _ in range(60)]
        for g in guesses:
            q, ok = self.solve(target, axis, g, 120)
            if ok and np.abs(q[[0, 1, 3, 4, 5]]).max() < 2 * np.pi and abs(q[2]) < np.pi and not least(self.touching(q)):
                if all(np.abs(q - o).max() > 0.3 for o in out):
                    out.append(q)
                if len(out) == most:
                    break
        return out

    def follow(self, points, axes, least=list):
        """Joint path through every nozzle pose. Tries several starting postures and keeps the one with the least joint travel.

        `least` may drop contacts that are meant to happen, such as a cutter near the part."""
        best, last = None, "The robot cannot reach the first point without touching something."
        for q0 in self.starts(points[0], axes[0], least=least):
            q, path, bad = np.array(q0), [], None
            for i, (p, a) in enumerate(zip(points, axes, strict=True)):
                q, ok = self.solve(p, a, q, 200 if i == 0 else 60)
                if not ok or np.abs(q).max() > 2 * np.pi or abs(q[2]) > np.pi:
                    bad = f"The robot cannot reach point {i + 1} of {len(points)}."
                    break
                path.append(q.copy())
            if bad is None:
                path = np.array(path)
                hit = next((t for t in (least(self.touching(x)) for x in path[::2]) if t), None)
                cost = np.abs(np.diff(path, axis=0)).sum() + (1000 if hit else 0)
                if best is None or cost < best[0]:
                    best = (cost, path, f"Too close: {hit[0]}." if hit else None)
            elif best is None:
                last = bad
        if best is None:
            return None, last
        return best[1], best[2]

    def play(self, t, q, dt=0.002, blend=0.10):
        """Follow a timed joint path with the arm's real torque limits and gravity. Returns times, joints, torques, and the path asked for.

        Corners are rounded over `blend` seconds, as a robot controller does. The torque sent is what the arm's own dynamics need for
        the path, plus a position and speed correction."""
        m, d = copy.copy(self.m), mujoco.MjData(self.m)
        m.opt.timestep = dt
        m.geom_contype[:], m.geom_conaffinity[:] = 0, 0
        d.qpos[:] = q[0]
        n = int(np.ceil(t[-1] / dt)) + 1
        T = np.arange(n) * dt
        Q = np.stack([np.interp(T, t, q[:, j]) for j in range(6)], 1)
        w = np.hanning(int(blend / dt) | 1)
        half = len(w) // 2
        Q = np.stack([np.convolve(np.pad(Q[:, j], half, mode="edge"), w / w.sum(), "valid") for j in range(6)], 1)
        V = np.gradient(Q, dt, axis=0)
        acc, force = np.gradient(V, dt, axis=0), np.zeros(6)
        got, tau = np.empty((n, 6)), np.empty((n, 6))
        kp, kd = m.actuator_gainprm[:, 0], -m.actuator_biasprm[:, 2]
        for k in range(n):
            mujoco.mj_mulM(m, d, force, acc[k])
            d.ctrl[:] = Q[k] + (kd * V[k] + d.qfrc_bias + force) / kp
            mujoco.mj_step(m, d)
            got[k], tau[k] = d.qpos, d.actuator_force
        return T, got, tau, Q


@lru_cache(maxsize=1)
def limits() -> dict:
    return dict(speed_deg=np.degrees(SPEED).round().tolist(), torque=TORQUE.tolist(), reach=1.3, payload=12.5)
