"""HTTP layer. No accounts and nothing is stored: uploads live in memory for a while under a random name."""

import json
import os
import secrets
import threading
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
import trimesh
from fastapi import APIRouter, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import __version__, cell, line, pallet, rules, stem, vision
from .job import METHODS, Job, Unreachable
from .paint import Limits, Spray, rate, score
from .parts import MOST, PARTS, Part, read_stl
from .robot import GUN_TILT, PLINTH, STATION, limits

BASE = os.getenv("MOULDLINE_BASE_PATH", "/mouldline")
DIST = Path(os.getenv("MOULDLINE_FRONTEND_DIST", Path(__file__).parents[2] / "frontend" / "dist"))
DATA = Path(__file__).parent / "data"
SLOTS = threading.BoundedSemaphore(2)
LOCK = threading.Lock()
JOBS: OrderedDict[str, object] = OrderedDict()
UPLOADS: OrderedDict[str, Part] = OrderedDict()
PartId = Annotated[str, Field(pattern=r"^[a-z0-9]{1,24}$")]


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class PaintAsk(Ask):
    part: PartId = "foot"
    flow: float = Field(4.0, ge=1, le=10)
    solids: float = Field(0.45, ge=0.2, le=0.8)
    angle: float = Field(32, ge=20, le=50)
    low: float = Field(40, ge=10, le=150)
    high: float = Field(120, ge=30, le=400)
    fastest: float = Field(0.6, ge=0.2, le=1.0)
    spacing: float = Field(55, ge=30, le=90)                               # millimetres between passes
    turn: float = Field(0, ge=-15, le=15)                                  # degrees, how the part lies on the belt
    shift: float = Field(0, ge=-40, le=40)                                 # millimetres along the belt


class SceneAsk(Ask):
    seed: int = Field(1, ge=0, le=2 ** 31)
    kind: Literal["foot", "block", "ramp", "base"] | None = None
    defect: Literal["good", "short", "flash", "stem", "dent"] | None = None
    size: float | None = Field(None, ge=2, le=80)
    noise: float = Field(1.0, ge=0, le=5)


class Fault(Ask):
    at: float = Field(ge=0, le=300)
    length: float = Field(ge=1, le=120)
    what: Literal["estop", "guard", "air", "fan", "robot", "sensor", "camera", "paint", "exit"]


class CellAsk(Ask):
    seconds: int = Field(150, ge=20, le=300)
    kind: Literal["foot", "block", "ramp", "base"] = "foot"
    paint_time: float = Field(20, ge=5, le=80)
    bad_share: float = Field(0.25, ge=0, le=1)
    seed: int = Field(0, ge=0, le=10 ** 6)
    faults: list[Fault] = Field([], max_length=8)
    source: str | None = Field(None, max_length=20_000)


class Source(Ask):
    source: str = Field(max_length=20_000)


class PalletAsk(Ask):
    length: float = Field(ge=20, le=1200)
    width: float = Field(ge=20, le=1200)
    height: float = Field(ge=5, le=1000)
    mass: float = Field(gt=0, le=200)
    max_height: float = Field(1500, ge=200, le=2400)
    max_mass: float = Field(1000, ge=10, le=1500)
    want: int | None = Field(None, ge=1, le=2000)


class StationAsk(Ask):
    name: str = Field(min_length=1, max_length=30)
    count: int = Field(ge=1, le=60)
    seconds: float = Field(ge=1, le=3600)
    spread: float = Field(0.15, ge=0, le=1)
    buffer: int = Field(1000, ge=1, le=1000)
    up: float = Field(0, ge=0, le=10_000)
    down: float = Field(0, ge=0, le=600)


class LineAsk(Ask):
    moulds: list[Annotated[float, Field(ge=20, le=1200)]] = Field([150, 180, 200, 240], min_length=1, max_length=12)
    stations: list[StationAsk] = Field(min_length=1, max_length=8)
    wall: float = Field(50, ge=2, le=100)
    air: float = Field(20, ge=0, le=35)
    goal: float = Field(40, ge=25, le=80)
    h: float = Field(10, ge=5, le=80)
    hours: float = Field(8, ge=2, le=12)


class busy:
    """Two heavy calculations at a time on this small computer. The rest wait their turn."""

    def __enter__(self):
        if not SLOTS.acquire(timeout=60):
            raise HTTPException(503, "The computer behind this demo is busy. Please try again in a minute.")

    def __exit__(self, *a):
        SLOTS.release()


def kept(key, make):
    with LOCK:
        if key in JOBS:
            JOBS.move_to_end(key)
            return JOBS[key]
    with busy():
        with LOCK:
            if key in JOBS:
                return JOBS[key]
        out = make()
    with LOCK:
        JOBS[key] = out
        while len(JOBS) > 24:
            JOBS.popitem(last=False)
    return out


def find(pid) -> Part:
    p = PARTS.get(pid) or UPLOADS.get(pid)
    if p is None:
        raise HTTPException(404, "This part is no longer here. Please load it again.")
    return p


def settings(a: PaintAsk):
    if a.high < a.low * 1.2:
        raise HTTPException(422, "The thickest film must be at least 20% above the thinnest.")
    return Spray(flow=a.flow, solids=a.solids, angle=a.angle), Limits(low=a.low, high=a.high, fastest=a.fastest)


def make_job(a: PaintAsk, turned=True):
    spray, lim = settings(a)
    where = dict(yaw=np.radians(a.turn), shift=(0.0, a.shift / 1000)) if turned else {}
    try:
        return Job(find(a.part).mesh, spray, lim, spacing=a.spacing / 1000, **where)
    except Unreachable as e:
        raise HTTPException(422, f"{e} Try the part another way round, or a smaller part.") from e


def ints(x, by):
    return np.round(np.asarray(x) * by).astype(int).ravel().tolist()


def paint_run(a: PaintAsk) -> dict:
    j = make_job(a)
    show = j.mesh.copy()
    if len(show.faces) < 8000:
        v, f = trimesh.remesh.subdivide_to_size(show.vertices, show.faces, 0.02, max_iter=12)
        show = trimesh.Trimesh(v, f, process=False)
    mid, nor = show.triangles_center, show.face_normals
    out = []
    for m in METHODS:
        try:
            r = j.result(m)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        s = r["sim"]
        k = slice(None, None, 10)                                              # every 20 ms
        q, on = s["q"][k], s["on"][k]
        pose = [j.robot.nozzle(x) for x in q]
        film = np.zeros(len(mid))
        P = (np.array([p for p, _ in pose]) - STATION - j.shift) @ j.turn
        A = np.array([z for _, z in pose]) @ j.turn
        for c in range(0, len(mid), 2000):
            film[c:c + 2000] = rate(mid[c:c + 2000], nor[c:c + 2000], P[on], A[on], j.spray).sum(1) * 0.02
        out.append(dict(id=m, name=r["name"], gun_time=r["motion"].gun_time, cycle=r["cycle"], paint_ml=r["paint_ml"], on_part=r["on_part"], planned=r["score"],
                        simulated=s["score"], error_mm=s["error_mm"], torque=s["torque"], joint_speed=s["speed"], touch=r["touch"],
                        speed=np.round(r["speed"], 3).tolist(), film=ints(film, 10), hist=np.histogram(s["film"][j.keep], bins=25, range=(0, 250))[0].tolist(),
                        trace=dict(dt=0.02, q=ints(q, 1e4), on=on.astype(int).tolist(), nozzle=ints([p for p, _ in pose], 1e4), axis=ints([z for _, z in pose], 1e4))))
    blind = None
    if a.turn or a.shift:
        film = j.missed(j.dwell("best"), np.radians(a.turn), (0.0, a.shift / 1000))
        blind = score(film[j.keep], j.lim)
    return dict(part=a.part, box=j.mesh.extents.tolist(), area=float(j.mesh.area), turn=a.turn, shift=a.shift, faces=ints(show.triangles, 1e4), methods=out, blind=blind,
                path=dict(gun=ints(j.gun, 1e4), run=j.run.tolist()), spray=dict(flow=a.flow, solids=a.solids, angle=a.angle, beta=j.spray.beta, cling=j.spray.cling),
                limits=dict(low=a.low, high=a.high))


api = APIRouter(prefix="/api")


@api.get("/health")
def health() -> dict:
    return dict(ok=True, version=__version__)


@api.get("/meta")
def meta() -> dict:
    return dict(version=__version__, parts=[dict(id=p.id, name=p.name, box=(p.box * 1000).round().tolist(), mass=p.mass, wall=p.wall * 1000) for p in PARTS.values()],
                faults=cell.FAULTS, states=cell.STATES, alarms=cell.ALARMS, kinds=vision.KINDS, rules=rules.RULES, source=cell.SOURCE, methods=METHODS,
                robot=limits() | dict(plinth=PLINTH, station=STATION.tolist(), gun_tilt=float(GUN_TILT)), vision=json.loads((DATA / "vision_eval.json").read_text()))


@api.post("/upload")
def upload(file: Annotated[UploadFile, File()], mass: float = 10.0) -> dict:
    data = file.file.read(MOST["bytes"] + 1)
    try:
        mesh = read_stl(data)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    pid = "u" + secrets.token_hex(8)
    with LOCK:
        UPLOADS[pid] = Part(pid, "Your part", mesh, min(max(mass, 0.1), 200), float(mesh.extents.min()))
        while len(UPLOADS) > 30:
            UPLOADS.popitem(last=False)
    return dict(id=pid, name="Your part", box=(mesh.extents * 1000).round().tolist(), faces=len(mesh.faces), closed=bool(mesh.is_watertight))


@api.post("/paint")
def paint(a: PaintAsk) -> dict:
    return kept("paint" + a.model_dump_json(), lambda: paint_run(a))


@api.post("/sweep")
def sweep(a: PaintAsk) -> dict:
    """Paint used against cycle time for several paint flows. The path and the robot stay the same, so only the speeds are planned again."""
    def make():
        j = make_job(a)
        flows, F, rows = [2, 3, 4, 5, 6, 8], j.F / a.flow, []
        for f in flows:
            j.F, j.spray = F * f, Spray(flow=f, solids=a.solids, angle=a.angle)
            for m in METHODS:
                try:
                    r = j.result(m, simulate=False)
                except ValueError:
                    continue
                rows.append(dict(method=m, flow=f, paint_ml=r["paint_ml"], cycle=r["cycle"], covered=r["score"]["covered"], over=r["score"]["over"]))
        return dict(rows=rows)
    return kept("sweep" + a.model_dump_json(), make)


@api.post("/vision")
def look(a: SceneAsk) -> dict:
    with busy():
        s = vision.make_scene(a.seed, a.kind, a.defect, noise=a.noise / 1000, size=a.size)
        out = dict(truth=dict(part=s.kind, pose=s.pose, defect=s.defect, size=s.size, where=s.where), shape=vision.SHAPE, px=vision.PX,
                   image=np.nan_to_num(np.round(s.image * 1e4), nan=-9999).astype(int).ravel().tolist())
        try:
            r = vision.inspect(s.image)
        except ValueError as e:
            return out | dict(result=None, why=str(e))
    found = r["defects"][0] if r["verdict"] == "stem" else None
    if found:
        with busy():
            out["cut"] = stem.plan(PARTS[r["part"]], r["pose"], found["x"], found["y"])
    residual = ints(np.clip(r.pop("residual"), -0.05, 0.05), 1e4)
    e = dict(place_mm=1000 * float(np.hypot(r["pose"][0] - s.pose[0], r["pose"][1] - s.pose[1])), turn_deg=float(np.degrees(vision.yaw_error(s.kind, r["pose"][2], s.pose[2]))))
    return out | dict(result=r, residual=residual, error=e if r["part"] == s.kind else None, outline=(PARTS[r["part"]].box[:2] / 2).tolist())


@api.post("/cell")
def run_cell(a: CellAsk) -> dict:
    with busy():
        try:
            return cell.simulate(a.seconds, a.kind, a.paint_time, [(f.at, f.length, f.what) for f in a.faults], a.seed, a.bad_share, a.source or cell.SOURCE)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e


@api.post("/check")
def check(a: Source) -> dict:
    with busy():
        try:
            return rules.check(a.source)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e


@api.post("/pallet")
def stack(a: PalletAsk) -> dict:
    with busy():
        try:
            return pallet.plan(**a.model_dump())
        except ValueError as e:
            raise HTTPException(422, str(e)) from e


@api.post("/line")
def shift(a: LineAsk) -> dict:
    with busy():
        try:
            t, curve = line.cooling(a.wall / 1000, air=a.air, goal=a.goal, h=a.h)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        out = line.compare([line.Station(**s.model_dump()) for s in a.stations], a.moulds, t, a.hours, warm=min(6.0, t / 3600 + 1), runs=8)
    step = max(1, len(curve) // 80)
    return out | dict(cool_min=t / 60, cooled=curve[-1][1] <= a.goal, curve=[dict(min=c[0] / 60, middle=c[1], surface=c[2]) for c in [*curve[::step], curve[-1]]])


def warm():
    """Work out the four sample parts at start, so that the first visitor does not wait."""
    for p in PARTS:
        paint(PaintAsk(part=p))


@asynccontextmanager
async def life(_):
    if os.getenv("MOULDLINE_WARM", "1") == "1":
        threading.Thread(target=warm, daemon=True).start()
    yield


app = FastAPI(lifespan=life, title="MouldLine", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=2000, compresslevel=5)


@app.middleware("http")
async def guard(request, call_next):
    if int(request.headers.get("content-length") or 0) > MOST["bytes"] + 20_000:
        return JSONResponse({"detail": "The file is larger than 4 MB."}, 413)
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; worker-src 'self' blob:; frame-ancestors 'none'"
    return r


app.include_router(api, prefix=BASE)


@app.get("/")
def root():
    return RedirectResponse(BASE + "/")


if DIST.exists():
    app.mount(BASE, StaticFiles(directory=DIST, html=True))
