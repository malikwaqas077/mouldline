import numpy as np
import pytest

from mouldline.parts import PARTS
from mouldline.stem import plan
from mouldline.vision import SHAPE, height_map, inspect, make_scene, yaw_error


@pytest.mark.parametrize("kind", list(PARTS))
def test_finds_part_and_place(kind):
    s = make_scene(77, kind, "good")
    r = inspect(s.image)
    assert (r["part"], r["verdict"]) == (kind, "good")
    assert np.hypot(r["pose"][0] - s.pose[0], r["pose"][1] - s.pose[1]) < 0.004
    assert np.degrees(yaw_error(kind, r["pose"][2], s.pose[2])) < 1


@pytest.mark.parametrize("defect, size", [("short", 50), ("flash", 15), ("stem", 30), ("dent", 8)])
@pytest.mark.parametrize("seed", [501, 502])
def test_finds_defects_where_they_are(defect, size, seed):
    s = make_scene(seed, "foot", defect, size=size)
    r = inspect(s.image)
    assert r["verdict"] == defect
    if defect in ("stem", "dent"):
        d = r["defects"][0]
        assert np.hypot(d["x"] - s.where[0], d["y"] - s.where[1]) < 0.015


def test_height_picture_matches_the_drawing():
    H, c = height_map(PARTS["block"].mesh)
    assert H.max() == pytest.approx(0.135, abs=1e-6)
    assert H[int(c[0]), int(c[1])] == pytest.approx(0.135, abs=1e-6)
    assert H[0, 0] == 0


@pytest.mark.parametrize("image", [np.zeros(SHAPE), np.full(SHAPE, np.nan), np.full(SHAPE, 0.2), np.random.default_rng(0).normal(0, 0.05, SHAPE)])
def test_says_so_when_there_is_no_part(image):
    with pytest.raises(ValueError):
        inspect(image)


def test_a_strange_object_is_refused():
    H = np.random.default_rng(1).normal(0, 0.001, SHAPE)
    H[60:240, 90:130] += 0.22
    with pytest.raises(ValueError, match="does not look like"):
        inspect(H)


def test_stem_can_be_cut_where_the_camera_found_it():
    s = make_scene(321, "foot", "stem", size=30)
    r = inspect(s.image)
    c = plan(PARTS["foot"], r["pose"], r["defects"][0]["x"], r["defects"][0]["y"])
    assert c["ok"] and 2 < c["seconds"] < 12


def test_stem_out_of_reach_is_said_so():
    assert not plan(PARTS["foot"], (0.9, 0, 0), 0.9, 0)["ok"]
