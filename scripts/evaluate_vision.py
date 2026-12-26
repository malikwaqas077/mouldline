"""Test the camera step on scenes it was never adjusted on. Thresholds were set on seeds 0 to 199, this uses 10,000 onwards."""

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from mouldline.vision import KINDS, inspect, make_scene, yaw_error

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
    table, place, turn, wrong, sizes = Counter(), [], [], 0, []
    for s in range(10_000, 10_000 + n):
        S = make_scene(s)
        try:
            r = inspect(S.image)
        except ValueError:
            table[S.defect, "refused"] += 1
            continue
        table[S.defect, r["verdict"]] += 1
        if r["part"] != S.kind:
            wrong += 1
        else:
            place.append(1000 * np.hypot(r["pose"][0] - S.pose[0], r["pose"][1] - S.pose[1]))
            turn.append(np.degrees(yaw_error(S.kind, r["pose"][2], S.pose[2])))
        if S.defect != "good":
            sizes.append((S.defect, S.size, r["verdict"] != "good"))
    curve = {}
    for k in KINDS:
        x = sorted((z, c) for d, z, c in sizes if d == k)
        if x:
            cut = np.array_split(np.array(x, float), 6)
            curve[k] = [dict(low=round(float(c[0, 0]), 1), high=round(float(c[-1, 0]), 1), n=len(c), caught=round(float(c[:, 1].mean()), 3)) for c in cut]
    out = dict(scenes=n, wrong_part=wrong, table={a: {b: table[a, b] for b in [*KINDS, "refused"]} for a in KINDS},
               place=[round(float(x), 2) for x in np.percentile(place, [50, 95, 100])], turn=[round(float(x), 2) for x in np.percentile(turn, [50, 95, 100])], curve=curve)
    Path(__file__).parents[1].joinpath("backend/mouldline/data/vision_eval.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
