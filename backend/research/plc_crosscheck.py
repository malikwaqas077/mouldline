"""Run the same inputs through this project's interpreter and through C made by MATIEC, an independent IEC 61131-3 compiler.

    python research/plc_crosscheck.py /path/to/matiec [scans]

MATIEC: https://github.com/beremiz/matiec (GPL-3, used here as an outside tool only)."""

import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from mouldline.cell import SCAN, SOURCE
from mouldline.plc.st import Machine
from mouldline.rules import random_inputs

WRAP = """
CONFIGURATION c
 RESOURCE r ON PLC
  TASK t(INTERVAL := T#50ms, PRIORITY := 0);
  PROGRAM p WITH t : Cell;
 END_RESOURCE
END_CONFIGURATION
"""


def compiled(matiec, names_in, names_out, folder):
    (folder / "cell.st").write_text(SOURCE + WRAP)
    subprocess.run([f"{matiec}/iec2c", "-I", f"{matiec}/lib", "-T", str(folder), str(folder / "cell.st")], check=True, capture_output=True)
    read = "\n".join(f'if (scanf("%d", &x) != 1) return 0; d.{n.upper()}.value = x;' for n in names_in)
    show = "\n".join(f'printf("%d ", (int)d.{n.upper()}.value);' for n in names_out)
    (folder / "main.c").write_text(f"""#include <stdio.h>
#include <string.h>
#include "iec_std_lib.h"
#include "accessor.h"
TIME __CURRENT_TIME; BOOL __DEBUG;
#include "POUS.h"
#include "POUS.c"
int main(void) {{ static CELL_data__ d; int x; long ms = 0; CELL_init__(&d, 0);
for (;;) {{ __CURRENT_TIME.tv_sec = ms / 1000; __CURRENT_TIME.tv_nsec = ms % 1000 * 1000000;
{read}
CELL_body__(&d);
{show}
puts(""); ms += {SCAN}; }} }}""")
    subprocess.run(["gcc", "-w", "-O1", "-I", f"{matiec}/lib/C", "-I", str(folder), str(folder / "main.c"), "-o", str(folder / "cell")], check=True)
    return folder / "cell"


if __name__ == "__main__":
    matiec, scans = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 200_000
    m = Machine(SOURCE)
    ins = [n for n, k in m.p.kind.items() if k == "input"]
    outs = [n for n, k in m.p.kind.items() if k == "output"]
    X = random_inputs(scans, 5).astype(int)
    with tempfile.TemporaryDirectory() as d:
        exe = compiled(matiec, ins, outs, Path(d))
        text = "\n".join(" ".join(map(str, row)) for row in X)
        other = np.array([line.split() for line in subprocess.run([str(exe)], input=text, capture_output=True, text=True, check=True).stdout.splitlines()], int)
    mine = np.array([[int(v) for v in m.scan(SCAN, **dict(zip(ins, map(bool, row), strict=True))).values()] for row in X])
    differ = np.flatnonzero((mine != other).any(1))
    states, alarms = np.bincount(mine[:, outs.index("State")], minlength=10), np.bincount(mine[:, outs.index("Alarm")], minlength=10)
    print(f"{scans:,} scans ({scans * SCAN / 3.6e6:.1f} hours of cell time). Scans that differ: {len(differ)}")
    print("Scans in each state:", {i: int(c) for i, c in enumerate(states) if c}, "| under each alarm:", {i: int(c) for i, c in enumerate(alarms) if c and i})
    if len(differ):
        k = differ[0]
        print("First difference at scan", k, dict(zip(outs, mine[k], strict=True)), dict(zip(outs, other[k], strict=True)))
        sys.exit(1)
