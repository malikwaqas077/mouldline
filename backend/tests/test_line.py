import math

import numpy as np
import pytest
from scipy.optimize import brentq

from mouldline.line import Station, compare, cooling, run
from mouldline.pallet import layer, plan


@pytest.mark.parametrize("wall, h", [(0.05, 10), (0.05, 40), (0.02, 10)])
def test_cooling_matches_the_exact_series(wall, h):
    t, curve = cooling(wall, h=h)
    half = wall / 2
    bi, fo = h * half / 0.17, 0.17 / 1.4e6 * t / half ** 2
    z = [brentq(lambda x: x * np.tan(x) - bi, n * np.pi + 1e-9, n * np.pi + np.pi / 2 - 1e-9) for n in range(30)]
    exact = 20 + 90 * sum(4 * np.sin(x) / (2 * x + np.sin(2 * x)) * np.exp(-x * x * fo) for x in z)
    assert curve[-1][1] == pytest.approx(exact, abs=0.4)


def test_queue_matches_erlang():
    lam, mu, c = 1 / 30, 1 / 60, 3
    a, rho = lam / mu, lam / mu / c
    p0 = 1 / (sum(a ** n / math.factorial(n) for n in range(c)) + a ** c / math.factorial(c) / (1 - rho))
    want = p0 * a ** c * rho / math.factorial(c) / (1 - rho) ** 2
    got = np.mean([run([Station("x", c, 60, 1)], [30], 0, hours=300, warm=5, arrive_cv=1, seed=s)["stations"][0]["waiting"] for s in range(4)])
    assert got == pytest.approx(want, rel=0.12)


def test_slowest_station_sets_the_output():
    r = compare([Station("a", 1, 20), Station("b", 1, 90), Station("c", 1, 10)], [60, 60], 600, runs=3)
    assert r["slowest"] == "b"
    assert r["made"] == pytest.approx(8 * 3600 / 90, rel=0.04)


def test_nothing_is_made_faster_than_it_is_moulded():
    r = compare([Station("a", 5, 5)], [100, 200], 600, runs=3)
    assert r["made"] == pytest.approx(r["supply"], rel=0.03)


@pytest.mark.parametrize("a, b, n", [(400, 300, 10), (600, 400, 5), (300, 200, 20), (500, 400, 6), (1200, 1000, 1)])
def test_known_pallet_layers(a, b, n):
    assert len(layer(a, b)) == n


def test_no_two_boxes_share_space_and_limits_hold():
    r = np.random.default_rng(0)
    for _ in range(40):
        a, b, h, m = r.uniform(150, 700), r.uniform(100, 500), r.uniform(20, 300), r.uniform(1, 25)
        p = plan(a, b, h, m)
        assert p["mass"] <= 1000 and p["height"] <= 1500
        for k in range(min(2, p["layers"])):
            q = [x for x in p["boxes"] if x["layer"] == k]
            for i, s in enumerate(q):
                assert s["x"] >= -1e-6 and s["x"] + s["w"] <= 1200 + 1e-6 and s["y"] >= -1e-6 and s["y"] + s["h"] <= 1000 + 1e-6
                for t in q[:i]:
                    assert min(s["x"] + s["w"], t["x"] + t["w"]) - max(s["x"], t["x"]) < 1e-6 or min(s["y"] + s["h"], t["y"] + t["h"]) - max(s["y"], t["y"]) < 1e-6
