import os

os.environ["MOULDLINE_WARM"] = "0"
import pytest
import trimesh
from fastapi.testclient import TestClient

from mouldline.api import app

c = TestClient(app)
B = "/mouldline/api/"


def test_meta_and_headers():
    r = c.get(B + "meta")
    assert r.status_code == 200 and len(r.json()["parts"]) == 4
    assert r.headers["x-content-type-options"] == "nosniff"


def test_upload_then_paint():
    data = trimesh.creation.cylinder(90, 50, sections=24).export(file_type="stl")
    p = c.post(B + "upload", files={"file": ("mine.stl", data)}).json()
    r = c.post(B + "paint", json={"part": p["id"]})
    assert r.status_code == 200
    m = r.json()["methods"]
    assert m[2]["paint_ml"] <= m[0]["paint_ml"] and len(m[0]["film"]) * 9 == len(r.json()["faces"])


@pytest.mark.parametrize("path, body, code", [
    ("paint", {"part": "nothere"}, 404), ("paint", {"part": "../etc"}, 422), ("paint", {"flow": 0}, 422), ("paint", {"low": 100, "high": 100}, 422), ("paint", {"extra": 1}, 422),
    ("vision", {"seed": -1}, 422), ("cell", {"seconds": 9999}, 422), ("cell", {"source": "PROGRAM"}, 422), ("check", {"source": "x" * 20001}, 422), ("check", {"source": ""}, 422),
    ("pallet", {"length": 1200, "width": 1200, "height": 10, "mass": 1}, 422), ("pallet", {"length": 30, "width": 30, "height": 10, "mass": 1}, 422),
    ("line", {"stations": []}, 422), ("line", {"stations": [{"name": "a", "count": 1, "seconds": 30}], "air": 35, "goal": 30}, 422)])
def test_bad_requests_get_a_reason(path, body, code):
    r = c.post(B + path, json=body)
    assert r.status_code == code and r.json()["detail"]


def test_bad_file():
    assert c.post(B + "upload", files={"file": ("a.stl", b"solid x\nendsolid x")}).status_code == 422
