# Manual

**Painting.** Pick a part or load an STL in millimetres, up to 800 mm long, 300 mm high and 4 MB. Choose how the gun speed is set and press Play. Grey is bare plastic, blue is too thin, orange is inside the limits, dark red is too thick. A new part takes about ten seconds.

**Camera.** Press "Random part and defect", or choose them. "Difference" shows what is higher or lower than the drawing. If the program is not sure, it says so and asks for a person.

**Control.** Add faults, then run the cell. The buttons beside the rules load ready-made edits. Any edit of your own is checked for mistakes first, with the line number.

**Stacking.** Orange boxes are my warnings, for example when a part is too heavy for the arm.

**Whole line.** Change the times to your own. They are guesses.

## To add a product
Add a `Part` to `backend/mouldline/parts.py` with its shape, weight and thickest section, and add how often its outline repeats in one turn to `FOLD` in `vision.py`. Run the tests and `scripts/evaluate_vision.py`.

## To change the arm
Replace `data/ur10e_core.xml`, the limits at the top of `robot.py`, and run `scripts/choose_layout.py`. Joint names and count must stay the same.

## Service
Set `MOULDLINE_BASE_PATH` to serve from another path. `MOULDLINE_WARM=0` skips preparing the sample parts at start. Nothing is stored: loaded parts are forgotten when the service restarts.
