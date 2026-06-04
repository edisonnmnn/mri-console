# MRI4ALL Open-Source Tools for Calculation of the Passive Shims
# NOTE: This branch is different from mri-passive-shimming, the other branch is used for development w/ the team

Please watch the <a href="https://www.youtube.com/embed/iKs5pwwoyoQ" target="_blank">video below</a> for an introduction to the tools provided in this repository.

[![Overview of the MRI4ALL Passive-Shim Tools](https://img.youtube.com/vi/iKs5pwwoyoQ/0.jpg)](https://www.youtube.com/watch?v=iKs5pwwoyoQ)

---

## How to run the passive-shim optimization

### 1. Activate the virtual environment

```bash
cd /Users/edison/repos/projects/maglite/mri4all/passive_shimming
source passive_shimming_env/bin/activate
```

If the venv path is broken (e.g., after moving the directory), recreate it in place:

```bash
/Library/Frameworks/Python.framework/Versions/3.11/bin/python3.11 -m venv passive_shimming_env --clear
source passive_shimming_env/bin/activate
pip install numpy matplotlib magpylib magpylib-material-response pymoo scipy pandas loguru cadquery openpyxl
```

### 2. Pick the right input field map

There are two field-map `.mat` files. **They are NOT interchangeable** — pick the one that matches your magnet:

| File | Purpose | Baseline |
|---|---|---|
| `map4_field.mat` | Demo data from the open-source MRI4ALL release | 2512 Hz |
| `slug_mapper_field.mat` | Measurement from the lab's slug-mapper hardware (Feb 17, 2026) | 5722 Hz |

The optimization script reads `filename2` near the top of `__init__` in the `MultiObjectiveMixedVariableProblem` class. Confirm it points to the field map for your magnet before running.

### 3. Run the optimizer

Use the cleaned-up FIXTEST version (more robust, magpylib 5.x compatible):

```bash
python Passive_shim_10_20_2023_FIXTEST.py
```

By default the script runs **20 generations** (line 310 of FIXTEST) for testing. For a real production run, increase to 750+ generations:

```python
res = minimize(problem, algorithm, ('n_gen', 750), verbose=True)
```

Expect the 750-generation run to take **several hours**.

### 4. What the script outputs

When the run finishes, you'll get files named after the final eta value:

- `passive_shim_eta_<value>.xlsx` — the **ledger** of optimized magnet positions, rotations, and sizes
- `passive_shim_eta_<value>.pkl` — pickle of ledger + B-field arrays for later reloading
- A 3D plot of the magnet placement

### 5. Export the design to printable CAD

Once you're satisfied with the ledger's eta value, edit `export_cad.py` to point at your new xlsx file:

```python
filename = os.path.join(_dir, 'passive_shim_eta_<value>.xlsx')
magcadexporter.export_dual_ring_trays(
    filename,
    inner_radius=65,
    wall_thickness=1.7,
    rail_outer_radius=71.5,
    rail_width=6.0,
    cluster_margin=3.0,
    pocket_clearance=0.15,
)
```

Then run:

```bash
python export_cad.py
```

This produces two STEP files — `_front_tray.step` and `_rear_tray.step` — meant to be 3D-printed as two separate parts.

### 6. Print and assemble

- Slice each STEP file (e.g., in PrusaSlicer) and 3D-print both halves.
- Press 3×3×3 mm cube magnets into the pockets at the angles indicated in the ledger.
- Install **both** halves; a single half alone can make the field *worse* than no shim at all.

---

## Terminology

| Term | What it means | Direction |
|---|---|---|
| Homogeneity | How uniform the field is | Higher = better |
| Inhomogeneity / ΔB0 / eta | How non-uniform the field is, in Hz | Lower = better |

The code's `eta` value (printed as "homogeneity = X Hz") is technically the *inhomogeneity* — `42580 × std(B_x − mean(B_x))`. Lower is better.

---

## Files in this directory

| File | Role |
|---|---|
| `Passive_shim_10_20_2023.py` | Original optimizer script |
| `magsimulator.py` | Core simulation library (B-field calculation, ledger loading) |
| `magcadexporter.py` | Converts a ledger XLSX into CAD/STEP files |
| `export_cad.py` | Driver script for exporting CAD from a chosen ledger |
| `map4_pos.mat` | Sensor-point positions (used by all runs) |
| `map4_field.mat` | Demo field map from open source |
| `slug_mapper_field.mat` | Lab-measured field map |
| `template_3mm_magnet_v1.step` | Cube-magnet CAD template |
| `passive_shim_eta_*.xlsx` | Saved magnet-position ledgers from past runs |
| `cad_files/` | Printable tray geometry and G-code |
| `eta1279/` | CAD output for the eta=1279.95 design |

---

## Notes and gotchas

- **magpylib version**: The original script was written for magpylib 4.x. In magpylib 5.x, the `magnetization` parameter expects A/m instead of mT. The FIXTEST script and `compute_partial_homogeneity.py` use `polarization=[1.27, 0, 0]` (Tesla) instead, which is correct for v5.
- **Don't mix field maps and ledgers from different magnets.** A ledger optimized against one field map will not improve a different magnet, and may make it worse. Always re-run the optimizer when the magnet measurement changes.
- **Outermost rings may not fit the tray.** The CAD tray has fewer pockets than the full ledger because the outermost rings (Z near ±150 mm) need rim clearance. Count pockets in the printed CAD to know which subset will actually be installed.
