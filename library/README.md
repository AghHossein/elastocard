# elastocard material library

30 entries (v0.2): 1 natural rubber, 22 silicones from three labs (several grades appear from two or three labs, which shows lab-to-lab scatter), 2 magnetorheological elastomers, 2 TPUs, 2 foams and 1 hydrogel.

Each `*.yaml` file contains one material from one source: the measured test curves, the source and licence, what we did to the raw data, and (once fitted) the material cards.

| id | class | grade | tests | source (licence) |
|---|---|---|---|---|
| `natural-rubber-treloar-1944` | natural rubber | A | uniaxial, equibiaxial, pure shear | Treloar 1944 via Holthusen et al. 2026 (CC BY 4.0) |
| `dragon-skin-10-clemente2024` | silicone | C | tension (n=2), compression (n=5) | Clemente & Lippi 2024, MAGNELIQ (CC BY 4.0) |
| `dragon-skin-10m-bernat2026` | silicone | B | tension (n=3) | Bernat et al. 2026 (CC BY 4.0) |
| `dragon-skin-20-clemente2024` | silicone | C | tension (n=4), compression (n=5) | Clemente & Lippi 2024, MAGNELIQ (CC BY 4.0) |
| `dragon-skin-20-roels2025` | silicone | B | tension (n=4), compression (n=6), relaxation | Roels et al. 2025 (CC BY 4.0) |
| `dragon-skin-30-bernat2026` | silicone | B | tension (n=4) | Bernat et al. 2026 (CC BY 4.0) |
| `dragon-skin-30-clemente2024` | silicone | C | tension, compression | Clemente & Lippi 2024, MAGNELIQ (CC BY 4.0) |
| `dragon-skin-30-roels2025` | silicone | B | tension (n=4), compression (n=5), relaxation | Roels et al. 2025 (CC BY 4.0) |
| `ecoflex-00-10-clemente2024` | silicone | C | tension (n=3), compression (n=5) | Clemente & Lippi 2024, MAGNELIQ (CC BY 4.0) |
| `ecoflex-00-20-clemente2024` | silicone | C | tension (n=5), compression (n=5) | Clemente & Lippi 2024, MAGNELIQ (CC BY 4.0) |
| `ecoflex-00-20-roels2025` | silicone | B | tension (n=6), compression (n=3), relaxation | Roels et al. 2025 (CC BY 4.0) |
| `ecoflex-00-30-bernat2026` | silicone | B | tension (n=7) | Bernat et al. 2026 (CC BY 4.0) |
| `ecoflex-00-30-clemente2024` | silicone | C | tension (n=5), compression (n=4) | Clemente & Lippi 2024, MAGNELIQ (CC BY 4.0) |
| `ecoflex-00-30-roels2025` | silicone | B | tension (n=3), compression (n=5), relaxation | Roels et al. 2025 (CC BY 4.0) |
| `ecoflex-00-45-clemente2024` | silicone | C | tension (n=5), compression (n=5) | Clemente & Lippi 2024, MAGNELIQ (CC BY 4.0) |
| `ecoflex-00-50-bernat2026` | silicone | B | tension (n=5) | Bernat et al. 2026 (CC BY 4.0) |
| `ecoflex-00-50-clemente2024` | silicone | C | tension (n=5), compression (n=5) | Clemente & Lippi 2024, MAGNELIQ (CC BY 4.0) |
| `ecoflex-00-50-roels2025` | silicone | B | tension (n=4), compression (n=3), relaxation | Roels et al. 2025 (CC BY 4.0) |
| `mold-max-14nv-roels2025` | silicone | B | tension (n=2), compression (n=5), relaxation | Roels et al. 2025 (CC BY 4.0) |
| `mold-star-15-bernat2026` | silicone | B | tension (n=5) | Bernat et al. 2026 (CC BY 4.0) |
| `mold-star-30-bernat2026` | silicone | B | tension (n=5) | Bernat et al. 2026 (CC BY 4.0) |
| `mold-star-30-roels2025` | silicone | B | tension (n=5), compression (n=4), relaxation | Roels et al. 2025 (CC BY 4.0) |
| `smooth-sil-960-bernat2026` | silicone | B | tension (n=6) | Bernat et al. 2026 (CC BY 4.0) |
| `ecoflex-00-30-cip30-bernat2026` | magnetorheological elastomer | C | tension (n=5) | Bernat et al. 2026 (CC BY 4.0) |
| `ecoflex-00-30-cip70-bernat2026` | magnetorheological elastomer | C | tension (n=3) | Bernat et al. 2026 (CC BY 4.0) |
| `filaflex-60a-roels2025` | TPU | B | tension (n=5), compression (n=3), relaxation | Roels et al. 2025 (CC BY 4.0) |
| `ninjatek-cheetah-roels2025` | TPU | B | tension (n=5), compression (n=3), relaxation | Roels et al. 2025 (CC BY 4.0) |
| `pu-foam-ppi10-ruf2023` | foam (compressible) | C | compression | Ruf, Steeb et al. 2023, DaRUS (CC BY 4.0) |
| `vinyl-nitrile-foam-vn600-nist2022` | foam (compressible) | C | compression (n=3) | NIST, Landauer et al. 2022 (NIST data licence) |
| `pva-hydrogel-schelkow2026` | hydrogel | C | compression (n=3), relaxation | Schelkow et al. 2026 (CC BY 4.0) |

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
properties:                         # optional scalar properties; each key is a LIST (one item per source)
  density:             [{value, unit: g/cm3, standard, source, ref, note}]
  shore_hardness:      [{value, scale: A | "00" | D, unit, standard, source, ref}]
  stretch_at_break:    [{value, std, min, n, unit: "-", source: dataset, note}]   # lower_bound: true if no specimen broke
  stress_at_break:     [{value, std, min, n, unit: MPa, measure: nominal, source: dataset}]
  tensile_strength:    [{value, unit: MPa, standard, source: datasheet, ref}]
  elongation_at_break: [{value, unit: "%", standard, source, ref}]
  modulus_100:         [{value, unit: MPa, ...}]     # stress at 100 % elongation
  tear_strength:       [{value, unit: kN/m, standard, ...}]
  # source: dataset (computed by us from the raw files) | paper | datasheet (maker's typical value, not the
  # tested batch); standard: null when the datasheet prints none; values we were unsure of are left out
property_refs: {ref-id: {title, publisher, url, retrieved}}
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
- `recommended`: only fits Drucker-stable in all three modes for 0.1 <= stretch <= 10 (and not ill-conditioned) qualify; among them the model with the fewest parameters within 10 % (or 0.5 point) of the best. Unstable fits stay as alternatives; their card headers print the stable ranges.
- Each model block stores parameters, mu0, per-curve errors, Drucker stable ranges per mode, and warnings.
- `ecoflex-00-10-clemente2024`: tension and compression fitted separately (`subsets`); the small-strain moduli differ by a factor of about 6, so there is no joint card.
- `pu-foam-ppi10-ruf2023`, `vinyl-nitrile-foam-vn600-nist2022`: no card (compressible foams need a hyperfoam model).
- Entries added in v0.2 have `cards: {}` until `fit_entries.py` is rerun.
- `pva-hydrogel-schelkow2026`: Prony series fitted to the 30 s relaxation hold (normalized by the first point); the ramp fit is treated as the instantaneous response, which is an approximation.

## Rebuilding the entries
`library/tools/build_entries.py` rebuilds every entry from the raw published files (download links in `docs/datasets.md`):

```
python library/tools/build_entries.py --raw <folder with the raw downloads>
```

The raw files are not redistributed in this repository. The entries contain re-sampled curves only, with attribution.

## Adding a material
Only add data whose licence permits redistribution (CC BY, CC0, or public domain such as NIST data). Give the full citation and the attribution text, and list every processing step. Product names only identify the material that was tested. They imply no endorsement by the manufacturer and no affiliation with it.
