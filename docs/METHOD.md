# Methods and checks

## Painting
**Spray.** Paint leaves the nozzle in a round fan. The share landing at distance r from the middle of a flat plate at distance h is a beta profile, `b / (pi R²) (1 - r²/R²)^(b-1)`, with `R = h tan(angle/2)` and b = 2.3. A tilted or nearer surface follows from geometry: each ray carries the same paint wherever it lands. This form of model is described by Balkan and Arikan (1999).

*Check:* on a wide plate the paint that lands equals the paint aimed, within 0.1%, at three gun angles.

**Path.** Straight passes over the top, then once round the sides with the gun leaning in 50°.

**Speed.** With the path fixed, film thickness is linear in the time spent on each 2 cm of path. So the least paint that keeps the film between the limits is a linear programme, solved with HiGHS. It also has:
- a lower limit on time from the arm's joint speeds,
- a limit of 25% on the change between neighbours, because an arm cannot change speed at once,
- a price for missing the limits, so that a few awkward points cannot force the whole part to be flooded.

The three methods aim at the same coverage (98% of the surface above 1.05 times the thinnest film), which makes the comparison fair. *Check:* 200 random speed plans that cover the part never use less paint than the programme's answer.

**Arm.** Joint angles come from a damped least-squares solver. Turning about the spray axis is left free. Ten starting postures are tried and the one with least joint travel wins. The motion is then played in MuJoCo with the arm's torque limits, and the film is worked out again from where the nozzle really went. Path error is under 6 mm on the sample parts.

**Layout.** The gun mount (75°) and robot distance (0.80 m) came from this table, made by `scripts/choose_layout.py`:

| Gun angle | Robot to belt centre | Barrier foot | Fence block | Speed ramp | Cone base |
|---|---|---|---|---|---|
| 45° | 0.72 m | yes | yes | touches | touches |
| 45° | 0.80 m | yes | yes | cannot reach | cannot reach |
| 45° | 0.88 m | cannot reach | cannot reach | cannot reach | cannot reach |
| 60° | 0.72 m | yes | yes | touches | touches |
| 60° | 0.80 m | yes | yes | yes | yes |
| 60° | 0.88 m | yes | yes | cannot reach | cannot reach |
| 75° | 0.72 m | yes | yes | yes | touches |
| 75° | 0.80 m | yes | yes | yes | yes |
| 75° | 0.88 m | yes | yes | cannot reach | cannot reach |
| 90° | 0.72 m | yes | yes | touches | yes |
| 90° | 0.80 m | yes | yes | touches | yes |
| 90° | 0.88 m | yes | yes | yes | cannot reach |

## Camera
A height picture at 3 mm per pixel. Steps: fill gaps, take out the belt's tilt, try every drawing at many angles, refine the best with a robust least-squares fit, then look at what still differs. Higher than the drawing is a stem or flash, lower is a short shot or a dent. Steep faces are left out of the dent check, because a real 3D camera loses them too.

*Check:* limits were set on seeds 0 to 199 and tested on seeds 10,000 to 11,999 (`scripts/evaluate_vision.py`). The pictures and the defects are simulated by the same author who wrote the detector, so real parts will be harder.

## Control
The interpreter covers BOOL, INT, REAL, TIME, IF, CASE and the standard timers, edges and counters. It has no loops, so an edited program always finishes.

*Checks:* (1) `research/plc_crosscheck.py` compiles the same file with MATIEC and compares all outputs on 200,000 scans of random inputs. Every state was visited, and every alarm except 8, which has its own test in the simulated cell. (2) `rules.py` tries eight rules on random inputs. Random trials can find a fault but cannot prove there is none.

## Cooling and line
Cooling is one-dimensional heat flow, implicit in time, with handbook PVC values (0.17 W/mK, 1400 kg/m³, 1000 J/kgK). It agrees with the exact series within 0.4 °C. The line model is a discrete-event simulation with random work times, limited buffers and stops. With one station it agrees with the Erlang C formula.

## Pallets
Layers of up to four blocks, one in each corner. Known cases (400 × 300 gives 10, 300 × 200 gives 20) come out right. Every second layer is mirrored or turned if each part still rests on at least 70% of its base.
