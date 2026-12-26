# MouldLine

**Automating the work after the mould: a robot that paints with less paint, a camera that needs no training, and a PLC program that visitors can try to break.**

[Live demo](https://waqas-thinkcentre-m91p.tail92ae0.ts.net/mouldline/) · [Two-minute video](https://github.com/malikwaqas077/mouldline/releases/tag/v0.1.0) · [Methods and checks](docs/METHOD.md) · [Manual](docs/MANUAL.md)

![Paint cell](docs/paint.png)

I built this for the University of Salford and Heyside Group KTP (ref 1225-502739649). It is my own work and is not affiliated with either. **Everything is simulated.** The part shapes are my own drawings, and no real robot, paint or product was used.

## What it does

| In the advert | In MouldLine |
|---|---|
| Painting | A UR10e sprays each part. Gun speed is planned to use the least paint that keeps the film inside its limits, then checked on a simulated arm with real torque and speed limits |
| Cooling | Heat flow through thick PVC gives the time before painting, and the rack space that needs |
| Stemming | The camera finds a stem left on the part, and the program plans the cut |
| Sorting | Names the product, finds its place, and rejects short shots, flash, sinks and dents |
| Control systems | The cell runs from an IEC 61131-3 Structured Text program, with nine faults to inject |
| Bespoke production line | A shift model shows which station holds the line back. Pallet patterns with weight, support and tipping checks |

## Results

Paint used for one part, at 4 ml/s and a dry film of 40 to 120 µm:

| Part | One speed | One speed per pass | Planned speed | Planned, against one speed |
|---|---|---|---|---|
| Barrier foot | 118 ml | 91 ml | 74 ml | 37% less |
| Fence block | 164 ml | 124 ml | 99 ml | 40% less |
| Speed ramp | 82 ml | 55 ml | 54 ml | 34% less |
| Cone base | 91 ml | 64 ml | 59 ml | 35% less |

- **The simple step gives most of the saving.** One speed per pass is easy to teach, and on flat parts it does nearly as well as full planning. I would start there.
- **Camera:** on 2,000 new simulated pictures it named the right product every time and rejected 3 of 798 good parts. It missed 62 of 1,202 defects, nearly all of them small.
- **PLC program:** my interpreter and [MATIEC](https://github.com/beremiz/matiec), a separate compiler, gave the same outputs on all 200,000 scans. MATIEC also caught a mistake of mine: a state named `MOVE`, which the standard reserves.
- **Two guard checks are better than one.** Removing any single guard door check breaks no rule, because the others still catch it. Remove them all and the checker finds it at once.

## Try this
1. **Painting:** load your own STL, or turn the part 10° to see what the camera is worth.
2. **Control:** press "Drop every guard check", then write your own change to the program.
3. **Whole line:** compare "By hand" with "Two more machines".

## How it fits together

```
backend/mouldline/
  paint.py    spray equation, gun path, least-paint programme
  robot.py    UR10e in MuJoCo: reach, contact, motion under torque limits
  job.py      path, speeds and motion joined, film measured from the simulated arm
  vision.py   simulated 3D camera, position and defects from the drawing
  stem.py     cutting off a stem
  plc/        Structured Text interpreter and cell.st, the cell's program
  cell.py     belt, sensors, operator and faults around the program
  rules.py    eight rules tried against random inputs
  pallet.py, line.py
research/plc_crosscheck.py    the MATIEC comparison
```

## Run it

```bash
docker compose up --build        # http://localhost:8520/mouldline/
```
or
```bash
cd frontend && npm ci && npm run build
cd ../backend && uv sync && uv run uvicorn mouldline.api:app --port 8520
uv run pytest                    # 107 tests, about a minute
```

## Limits
- The spray settings are typical figures, not measured. A test plate has to replace them before any saving is promised.
- Paint shadows, runs, drying and cutting force are not modelled.
- The PLC program is not a safety function. On a real cell the emergency stop and guards belong in a safety-rated controller.
- Solvent paint raises explosion questions (DSEAR) that come before the choice of robot.

UR10e model: [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie), BSD-3, licence in `backend/mouldline/data/`. MATIEC is GPL-3 and is only run as an outside tool, not included. Code: MIT licence.
