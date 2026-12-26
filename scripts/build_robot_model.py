"""Make the small robot model for the 3D view from MuJoCo Menagerie's UR10e (BSD-3).

    uv run --no-project --with trimesh,fast-simplification,mujoco,numpy,scipy python scripts/build_robot_model.py <menagerie>/universal_robots_ur10e frontend/public
"""

import json
import sys
from pathlib import Path

import mujoco
import numpy as np
import trimesh

src, out = Path(sys.argv[1]), Path(sys.argv[2])
m = mujoco.MjModel.from_xml_path(str(src / "ur10e.xml"))
bodies, blob, at = [], [], 0
for b in range(1, m.nbody):
    j = m.body_jntadr[b]
    item = dict(name=m.body(b).name, parent=int(m.body_parentid[b]) - 1, pos=m.body_pos[b].round(5).tolist(), quat=m.body_quat[b].round(6).tolist(),
                axis=m.jnt_axis[j].tolist() if j >= 0 else None, meshes=[])
    for g in range(m.ngeom):
        if m.geom_bodyid[g] != b or m.geom_group[g] != 2:
            continue
        k = m.geom_dataid[g]
        v = m.mesh_vert[m.mesh_vertadr[k]:m.mesh_vertadr[k] + m.mesh_vertnum[k]]
        f = m.mesh_face[m.mesh_faceadr[k]:m.mesh_faceadr[k] + m.mesh_facenum[k]]
        R = np.zeros(9)
        mujoco.mju_quat2Mat(R, m.geom_quat[g])
        mesh = trimesh.Trimesh(v @ R.reshape(3, 3).T + m.geom_pos[g], f)
        mesh.merge_vertices()
        want = 1400
        if len(mesh.faces) > want:
            mesh = mesh.simplify_quadric_decimation(face_count=want)
        tri = mesh.triangles.reshape(-1, 3)
        data = np.round(tri * 1e4).astype("<i2")
        rgba = m.mat_rgba[m.geom_matid[g]] if m.geom_matid[g] >= 0 else m.geom_rgba[g]
        item["meshes"].append(dict(at=at, count=len(data), color=np.asarray(rgba[:3]).round(3).tolist()))
        blob.append(data.tobytes())
        at += len(data)
    bodies.append(item)
(out / "robot.bin").write_bytes(b"".join(blob))
(out / "robot.json").write_text(json.dumps(dict(unit=1e-4, bodies=bodies)))
print(len(bodies), "bodies,", at // 3, "triangles,", sum(map(len, blob)) // 1024, "KB")
