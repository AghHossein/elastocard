# elastocard material library

Each `*.yaml` file contains one material from one source: the measured test curves, the source and licence, what we did to the raw data, and (once fitted) the material cards.

| id | class | grade | tests | source (licence) |
|---|---|---|---|---|
| `natural-rubber-treloar-1944` | natural rubber | A | uniaxial, equibiaxial, pure shear | Treloar 1944 via Holthusen et al. 2026 (CC BY 4.0) |
| `ecoflex-00-30-roels2025` | silicone | B | uniaxial tension (n=3) + compression (n=5) | Roels et al. 2025 (CC BY 4.0) |
| `dragon-skin-30-roels2025` | silicone | B | uniaxial tension (n=4) + compression (n=5) | Roels et al. 2025 (CC BY 4.0) |
| `mold-star-30-roels2025` | silicone | B | uniaxial tension (n=5) + compression (n=4) | Roels et al. 2025 (CC BY 4.0) |
| `mold-max-14nv-roels2025` | silicone (tin-cure) | B | uniaxial tension (n=2) + compression (n=5) | Roels et al. 2025 (CC BY 4.0) |
| `ecoflex-00-10-clemente2024` | silicone | C | uniaxial tension + compression (averages) | Clemente & Lippi 2024, MAGNELIQ (CC BY 4.0) |
| `filaflex-60a-roels2025` | TPU | B | uniaxial tension (n=5) + compression (n=3) | Roels et al. 2025 (CC BY 4.0) |
| `ninjatek-cheetah-roels2025` | TPU | B | uniaxial tension (n=5) + compression (n=3) | Roels et al. 2025 (CC BY 4.0) |
| `pu-foam-ppi10-ruf2023` | foam (compressible) | C | uniaxial compression, loading + unloading | Ruf, Steeb et al. 2023, DaRUS (CC BY 4.0) |
| `pva-hydrogel-schelkow2026` | hydrogel | C | uniaxial compression + 30 s relaxation | Schelkow et al. 2026 (CC BY 4.0) |

How the sources were chosen, and the ones left out: [`../docs/datasets.md`](../docs/datasets.md).

## Grades
- **A**: three homogeneous deformation modes (uniaxial, equibiaxial, pure shear) on one material. A fit is constrained in all modes.
- **B**: one mode (uniaxial tension, often with compression) with replicate specimens and scatter. A fit is reliable in uniaxial loading only. Check the Drucker stability range before using it in other states.
- **C**: one mode, either a single averaged curve or a curve derived from force and displacement with assumed geometry, or a known data-quality issue. Read the `caveats` block before use.

## Schema (`elastocard-library/0.1`)

```yaml
schema: elastocard-library/0.1
id: kebab-case-unique-id            # = file name
name: human-readable name
material_class: silicone | natural rubber | TPU | foam | hydrogel | ...
description: one sentence
grade: A | B | C
grade_reason: why this grade
compressible: false                 # true for foams: use a compressible (hyperfoam-type) model
source:
  citation: full reference(s)
  doi: dataset DOI
  url: https://doi.org/...
  paper_doi: DOI of the accompanying paper (if any)
  licence: {spdx: CC-BY-4.0, url: ..., attribution: "text to reproduce when you reuse the data", note: optional}
  retrieved: YYYY-MM-DD
conditions: {material, temperature_C, rate, specimen, machine, ...}   # as reported; null = not reported
tests:                              # homogeneous quasi-static curves
  - mode: uniaxial | equibiaxial | pure_shear     # compression = uniaxial with stretch < 1
    label: text
    stress_measure: nominal         # 1st Piola-Kirchhoff: force / undeformed area
    stress_unit: MPa
    n_specimens: 3
    stretch: [1.0, ...]             # increasing
    stress: [0.0, ...]              # negative in compression
    stress_std: [...]               # optional: sample std over specimens
    note: optional
relaxation:                         # optional, for Prony fits
  - {mode, label, strain, time_unit: s, stress_measure, stress_unit, time: [...], stress: [...],
     stress_std: [...], normalised: [...], note}
processing: [list of every change made to the raw data]
caveats: [list of known limitations]
cards: {}                           # filled by `elastocard fit` / `export`: fitted models, errors, stability range
```

## Cards (fitted)
`library/tools/fit_entries.py` fits every entry and writes its `cards` block (rerun it after `build_entries.py`; a rebuild keeps existing cards).

- Models: Neo-Hookean, Mooney-Rivlin 2, Yeoh, Ogden N=1-3, Arruda-Boyce, Gent (grade A also Mooney-Rivlin 5), all incompressible, Abaqus/CalculiX parameter convention. `elastocard.library.get_card(id, fmt)` converts to each code.
- Error: rms and max of (model - data) / max|data| per curve; each curve weighs the same. This measure is used because the small-strain points of the measured curves are noisy.
- `recommended`: among fits that are Drucker-stable over the data range and not ill-conditioned, a fit stable in all three modes for 0.1 <= stretch <= 10 is preferred when its error is within 25 % (or 1 point) of the best; then the model with the fewest parameters within 10 % (or 0.5 point).
- Each model block stores parameters, mu0, per-curve errors, Drucker stable ranges per mode, and warnings.
- `ecoflex-00-10-clemente2024`: tension and compression fitted separately (`subsets`); the small-strain moduli differ by a factor of about 6, so there is no joint card.
- `pu-foam-ppi10-ruf2023`: no card (compressible foam, needs a hyperfoam model: v0.2).
- `pva-hydrogel-schelkow2026`: Prony series fitted to the 30 s relaxation hold (normalized by the first point); the ramp fit is treated as the instantaneous response, which is an approximation.

## Rebuilding the entries
`library/tools/build_entries.py` rebuilds every entry from the raw published files (download links in `docs/datasets.md`):

```
python library/tools/build_entries.py --raw <folder with the raw downloads>
```

The raw files are not redistributed in this repository. The entries contain re-sampled curves only, with attribution.

## Adding a material
Only add data whose licence permits redistribution (CC BY, CC0, or public domain). Give the full citation and the attribution text, and list every processing step. Product names only identify the material that was tested. They imply no endorsement by the manufacturer and no affiliation with it.
