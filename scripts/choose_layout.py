"""Which gun mounting angle and robot distance reach every sample part without touching anything. Prints the table in docs/METHOD.md."""

import numpy as np

import mouldline.robot as R
from mouldline.paint import Spray, plan_path
from mouldline.parts import PARTS

if __name__ == "__main__":
    paths = {k: plan_path(p.mesh, Spray()) for k, p in PARTS.items()}
    print("| Gun angle | Robot to belt centre | " + " | ".join(p.name for p in PARTS.values()) + " |\n|---|---|" + "---|" * len(PARTS))
    for tilt in (45, 60, 75, 90):
        for x in (0.72, 0.80, 0.88):
            R.GUN_TILT, R.STATION = np.radians(tilt), np.array([x, 0, 0])
            row = []
            for k, p in PARTS.items():
                q, why = R.Robot(p.box).follow(paths[k][0] + R.STATION, paths[k][1])
                row.append("cannot reach" if q is None else "touches" if why else "yes")
            print(f"| {tilt}° | {x:.2f} m | " + " | ".join(row) + " |")
