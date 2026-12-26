"""Sample products, and any STL file a visitor brings. Lengths in metres, z up, sitting on z = 0, centred on x = y = 0.

The shapes are typical of traffic and fencing products. They are my own drawings, not Heyside's."""

import io
from dataclasses import dataclass

import numpy as np
import trimesh

MOST = dict(size=0.80, height=0.30, bytes=4_000_000, faces=20_000)


@dataclass(frozen=True)
class Part:
    id: str
    name: str
    mesh: trimesh.Trimesh
    mass: float
    wall: float                                     # thickest section, which decides how long it takes to cool

    @property
    def box(self):
        return self.mesh.extents


def loft(sections):
    """Join rings of points (same count, anticlockwise from above) from bottom to top and close both ends."""
    n = len(sections[0])
    v = np.concatenate(sections)
    f = []
    for k in range(len(sections) - 1):
        for i in range(n):
            a, b, c, d = k * n + i, k * n + (i + 1) % n, (k + 1) * n + i, (k + 1) * n + (i + 1) % n
            f += [(a, b, d), (a, d, c)]
    top = (len(sections) - 1) * n
    f += [(0, i + 1, i) for i in range(1, n - 1)] + [(top, top + i, top + i + 1) for i in range(1, n - 1)]
    m = trimesh.Trimesh(v, f, process=True)
    m.fix_normals()
    return m


def oct_(lx, ly, cut, z):
    x, y = lx / 2, ly / 2
    return np.array([(x, -y + cut, z), (x, y - cut, z), (x - cut, y, z), (-x + cut, y, z), (-x, y - cut, z), (-x, -y + cut, z), (-x + cut, -y, z), (x - cut, -y, z)])


def foot():
    return loft([oct_(0.25, 0.62, 0.05, 0), oct_(0.25, 0.62, 0.05, 0.035), oct_(0.17, 0.50, 0.04, 0.10), oct_(0.15, 0.24, 0.03, 0.115)])


def block():
    return loft([oct_(0.23, 0.68, 0.03, 0), oct_(0.23, 0.68, 0.03, 0.10), oct_(0.20, 0.64, 0.03, 0.135)])


def ramp():
    w, y = 0.42, 0.25
    ring = lambda ins, z: np.array([(w / 2 - ins, -y, z), (w / 2 - ins, y, z), (-w / 2 + ins, y, z), (-w / 2 + ins, -y, z)])       # noqa: E731
    return loft([ring(0, 0), ring(0.005, 0.012), ring(0.13, 0.055)])


def base():
    return loft([oct_(0.46, 0.46, 0.11, 0), oct_(0.46, 0.46, 0.11, 0.03), oct_(0.38, 0.38, 0.10, 0.045)])


PARTS = {p.id: p for p in (
    Part("foot", "Barrier foot", foot(), 12.0, 0.050), Part("block", "Fence block", block(), 18.0, 0.060),
    Part("ramp", "Speed ramp", ramp(), 9.0, 0.045), Part("base", "Cone base", base(), 6.0, 0.035))}


def read_stl(data: bytes) -> trimesh.Trimesh:
    """Read an STL in millimetres. It is placed flat, centred and turned so that its long side follows the belt."""
    if len(data) > MOST["bytes"]:
        raise ValueError("The file is larger than 4 MB.")
    try:
        m = trimesh.load(io.BytesIO(data), file_type="stl", force="mesh")
    except Exception as e:
        raise ValueError("This file could not be read as an STL.") from e
    if not isinstance(m, trimesh.Trimesh) or not len(m.faces) or not np.isfinite(m.vertices).all():
        raise ValueError("This file holds no usable surface.")
    if len(m.faces) > MOST["faces"]:
        raise ValueError(f"The part has {len(m.faces):,} triangles. The limit is {MOST['faces']:,}.")
    m.apply_scale(0.001)
    if m.extents[0] > m.extents[1]:
        m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 0, 1]))
    m.apply_translation([-m.bounds[:, 0].mean(), -m.bounds[:, 1].mean(), -m.bounds[0, 2]])
    if m.extents.max() > MOST["size"] or m.extents[2] > MOST["height"]:
        raise ValueError(f"The part is {' x '.join(f'{1000 * e:.0f}' for e in m.extents)} mm. The cell takes up to 800 mm long and 300 mm high. STL files must be in millimetres.")
    if m.extents.min() < 0.005:
        raise ValueError("The part is thinner than 5 mm. STL files must be in millimetres.")
    if not m.is_winding_consistent:
        m.fix_normals()
    return m


def samples(mesh, count=2500, seed=1):
    """Evenly spread surface points with outward normals and the area each one stands for."""
    p, f = trimesh.sample.sample_surface_even(mesh, count, seed=seed)
    return np.asarray(p), np.asarray(mesh.face_normals[f]), float(mesh.area) / len(p)
