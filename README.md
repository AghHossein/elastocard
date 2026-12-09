# elastocard

**Material cards for rubbers, silicones, foams and gels, from test curves to a checked FE input.**

elastocard fits hyperelastic and viscoelastic models to your stress–strain data and checks that the fit is stable. It then writes the material card for your FE code. It ships with a small library of openly licensed test data, and an AI agent can drive it through an MCP server.

- **Fit:** Neo-Hookean, Mooney-Rivlin (2/3/5), Yeoh, Ogden (N = 1–3), Arruda-Boyce, Gent. Prony series for relaxation. One or several test modes: uniaxial (tension and compression), equibiaxial, pure shear.
- **Check:** error per test mode, and Drucker stability over stretch 0.1–10 in all three modes, not only where you have data. You get a warning when a fit rests on a single mode.
- **Export** *(v0.1, in progress)*: Abaqus (`*HYPERELASTIC`, `*VISCOELASTIC`), Ansys MAPDL (`TB,HYPE`, `TB,PRONY`), COMSOL, LS-DYNA (`*MAT_077`, `*MAT_OGDEN_RUBBER`), CalculiX, FEBio. Each card header names the manual section it follows and its units.
- **Verify** *(v0.1, in progress)*: for CalculiX and FEBio, a one-element test runs the exported card and compares the result to the fit.
- **Library:** 10 materials (natural rubber, silicones, TPU, foam, hydrogel) with source, licence and data quality grade. See [library/](library/).
- **MCP server** *(v0.1, in progress)*: `search_materials`, `get_card`, `fit_curves`, `export_card`, `check_stability`.

Apache-2.0. Python ≥ 3.10. The core needs only numpy and scipy.

## 30-second example

```bash
pip install -e ".[library]"
```

```python
import yaml
from elastocard import TestCurve, fit

# Treloar's classic natural-rubber data: uniaxial, equibiaxial and pure shear
d = yaml.safe_load(open("library/natural-rubber-treloar-1944.yaml", encoding="utf-8"))
curves = [TestCurve(t["mode"], t["stretch"], t["stress"]) for t in d["tests"]]

res = fit(curves, "ogden3")
print(res.summary())
```

```
Ogden N=3: mu1 = 0.0160594, alpha1 = -1.84863, mu2 = 0.36258, alpha2 = 1.48518, mu3 = 0.00258481, alpha3 = 5.02657
  initial shear modulus mu0 = 0.381224
  uniaxial     n= 13  rms rel err   2.84 %  max   4.87 %  R2 0.99663
  equibiaxial  n= 13  rms rel err   1.93 %  max   3.43 %  R2 0.99899
  pure_shear   n= 13  rms rel err   3.48 %  max   9.26 %  R2 0.99848
Drucker stability, ogden3, stretch 0.1-10:
  uniaxial    : stable over the whole range
  equibiaxial : stable over the whole range
  pure_shear  : stable over the whole range
```

The same fit from the command line works on your own CSV files. Each file has two columns, stretch (or strain, with `--x strain`) and nominal stress:

```bash
elastocard fit uniaxial:ut.csv equibiaxial:et.csv -m all
```

With `-m all`, every model is fitted and compared on error and stability.

## Why another fitting tool?
- **Stability is checked, not assumed.** A Mooney-Rivlin or Ogden fit that looks good on uniaxial data can turn unstable in biaxial or shear loading, and your FE run then fails or gives nonsense far from the test data. elastocard checks the Drucker condition over a wide stretch range in all three modes. When the best fit is unstable, it reports this and prefers a stable fit.
- **Cards are tested, not just written** *(v0.1)*. Parameter conventions differ between codes, for example the factor 2 in Mooney-Rivlin or the scaling of Ogden μ. For the open solvers (CalculiX, FEBio), elastocard runs the exported card on one element and compares the stress with the fit.
- **Open data with a paper trail.** Every library entry records where the numbers came from, under which licence, and exactly how the raw data was processed.
- **Built for agents.** The functions are small and typed, and the MCP tool descriptions are written so an AI assistant can find a material, fit your data and hand you a card without guessing.

## Library

| Material | Class | Grade | Data |
|---|---|---|---|
| Natural rubber (Treloar 1944) | natural rubber | A | uniaxial, equibiaxial, pure shear |
| Ecoflex 00-30, Dragon Skin 30, Mold Star 30, Mold Max 14NV | silicone | B | uniaxial tension + compression, replicates |
| Ecoflex 00-10 | silicone | C | uniaxial tension + compression (averages) |
| Filaflex 60A, NinjaTek Cheetah | TPU | B | uniaxial tension + compression, replicates |
| Open-cell PU foam, 10 PPI | foam | C | uniaxial compression, loading/unloading |
| Freeze–thaw PVA hydrogel | hydrogel | C | compression + stress relaxation |

- **Grade A:** three deformation modes on one material.
- **Grade B:** one mode, with replicate specimens.
- **Grade C:** one mode, with caveats. Read the entry before use.

All data is CC BY 4.0, from the sources listed in [docs/datasets.md](docs/datasets.md). Product names only identify the tested material. They imply no endorsement by the manufacturer and no affiliation with it. Batch, cure and test rate change the result, so treat each card as "this lab, this batch" and use your own tests for design decisions.

**Contributing data:** if you have openly licensed curves (CC BY or CC0), open an issue or a pull request following [library/README.md](library/README.md).

## Status
v0.1 is in progress. Working now: fitting, Prony series, stability checks, per-mode errors, CSV input, the library. Coming in v0.1: exporters, solver verification, the MCP server. See [CHANGELOG.md](CHANGELOG.md).

## Licence and citation
Code: Apache-2.0. Library data: CC BY 4.0, from the original authors; each entry contains the required attribution. If you use a library entry, please cite the original dataset given in that entry.
