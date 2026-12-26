import numpy as np
import pytest
import trimesh
from scipy.spatial import cKDTree

from mouldline.job import METHODS, Job, Unreachable
from mouldline.paint import STEP, Limits, Spray, least_paint, plan_path, rate
from mouldline.parts import PARTS, read_stl, samples
from mouldline.robot import SPEED, STATION, Robot


def plate(n=201, size=0.4):
    g = np.stack(np.meshgrid(*[np.linspace(-size / 2, size / 2, n)] * 2), -1).reshape(-1, 2)
    return np.c_[g, np.zeros(len(g))], np.tile([0, 0, 1.0], (len(g), 1)), (size / (n - 1)) ** 2


@pytest.mark.parametrize("lean", [0, 0.5, 0.8])
def test_no_paint_appears_or_vanishes(lean):
    """On a plate wide enough to catch the whole fan, what lands equals what was aimed, at any angle."""
    p, n, cell = plate()
    axis = np.array([lean, 0, -1.0]) / np.hypot(lean, 1)
    s = Spray()
    landed = rate(p, n, np.array([-axis * 0.2]), axis[None], s).sum() * 1e-6 * cell * 1e6
    assert landed == pytest.approx(s.flow * s.solids * s.cling, rel=1e-3)


def test_paint_does_not_reach_the_back():
    p, n, _ = plate(21)
    assert rate(p, -n, np.array([[0, 0, 0.2]]), np.array([[0, 0, -1.0]]), Spray()).max() == 0


@pytest.fixture(scope="module")
def foot():
    return Job(PARTS["foot"].mesh)


def test_planned_speeds_use_least_paint(foot):
    r = {m: foot.result(m, simulate=False) for m in METHODS}
    assert r["best"]["paint_ml"] < r["pass"]["paint_ml"] < r["one"]["paint_ml"]
    assert all(x["score"]["covered"] >= 0.975 for x in r.values())


def test_plan_beats_random_speeds(foot):
    """Any random speed plan that covers the part uses at least as much paint as the programme's answer without the smoothness rule."""
    F, lim = foot.F[foot.keep], Limits(high=1e6)
    best = least_paint(F, lim, foot.run, need=0.98, smooth=50).sum()
    r = np.random.default_rng(0)
    for _ in range(200):
        t = np.maximum(r.lognormal(0, 0.4, F.shape[1]), 1e-3)
        t *= lim.low / np.quantile(F @ t, 0.02)
        assert np.maximum(t, STEP / lim.fastest).sum() >= best * 0.98


@pytest.mark.parametrize("part", list(PARTS))
def test_arm_follows_the_plan(part):
    j = Job(PARTS[part].mesh)
    r = j.result("best")
    assert r["touch"] is None
    s = r["sim"]
    assert s["error_mm"] < 8
    assert max(s["speed"]) <= 1.0
    assert s["score"]["covered"] > 0.95


def test_a_turned_part_needs_the_camera():
    turned = Job(PARTS["foot"].mesh, yaw=np.radians(10), shift=(0.0, 0.025))
    t = turned.dwell("best")
    blind = turned.missed(t, np.radians(10), (0.0, 0.025))[turned.keep]
    seen = (turned.F @ t)[turned.keep]
    assert np.mean(blind > 39) < np.mean(seen > 39) - 0.03


def test_nozzle_is_where_the_path_says(foot):
    for k in range(0, len(foot.q), 40):
        p, z = foot.robot.nozzle(foot.q[k])
        assert np.linalg.norm(p - foot.gun[k] - STATION) < 1e-3
        assert z @ foot.axis[k] > 0.99999


def test_standing_still_needs_no_torque_beyond_limits():
    """Held against gravity, each joint stays put."""
    r = Robot()
    q = np.array([3.0, -1.9, 2.0, -1.7, -1.57, 0.0])
    _, got, tau, _ = r.play(np.array([0, 1.0]), np.array([q, q]))
    assert np.abs(got[-1] - q).max() < 1e-3
    assert (np.abs(tau[-1]) < [330, 330, 150, 56, 56, 56]).all()


def test_robot_refuses_what_it_cannot_reach():
    with pytest.raises(Unreachable):
        Job(trimesh.creation.box((0.75, 0.79, 0.25)).apply_translation([0, 0, 0.125]))


def test_joint_speed_floor_is_kept(foot):
    for m in METHODS:
        t = foot.dwell(m)
        same = foot.run[1:] == foot.run[:-1]
        v = np.abs(np.diff(foot.q, axis=0))[same] / ((t[1:] + t[:-1]) / 2)[same][:, None]
        assert (v <= SPEED * 0.86).all()


def test_path_stays_a_nozzle_length_away():
    g, a, _ = plan_path(PARTS["ramp"].mesh, Spray())
    d = cKDTree(samples(PARTS["ramp"].mesh, 4000)[0]).query(g)[0]
    assert d.min() > 0.09


@pytest.mark.parametrize("data, says", [(b"hello", "no usable"), (b"", "no usable")])
def test_bad_stl(data, says):
    with pytest.raises(ValueError, match=says):
        read_stl(data)


def test_stl_in_metres_is_refused_with_a_reason():
    with pytest.raises(ValueError, match="millimetres"):
        read_stl(trimesh.creation.box((0.2, 0.3, 0.1)).export(file_type="stl"))
