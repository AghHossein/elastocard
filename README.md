# elastocard

**Material cards for rubbers, silicones, foams and gels, from test curves to a checked FE input.**

elastocard fits hyperelastic and viscoelastic models to your stress–strain data and checks that the fit is stable. It then writes the material card for your FE code. It ships with a small library of openly licensed test data, and an AI agent can drive it through an MCP server.

- **Fit:** Neo-Hookean, Mooney-Rivlin (2/3/5), Yeoh, Ogden (N = 1–3), Arruda-Boyce, Gent. Prony series for relaxation. One or several test modes: uniaxial (tension and compression), equibiaxial, pure shear.
- **Check:** error per test mode, and Drucker stability over stretch 0.1–10 in all three modes, not only where you have data. You get a warning when a fit rests on a single mode.
- **Export:** Abaqus (`*HYPERELASTIC`, `*VISCOELASTIC`), Ansys MAPDL (`TB,HYPER`, `TB,PRONY`), COMSOL (parameter file), LS-DYNA (`*MAT_HYPERELASTIC_RUBBER`, `*MAT_OGDEN_RUBBER`), CalculiX, FEBio. Each card header names the manual section it follows, the conversion applied, the units, the Drucker-stable range and how far the format has been verified (table below).
- **Verify:** for CalculiX, `elastocard check` runs the exported card on one element (uniaxial, equibiaxial, pure shear; tension and compression) and compares the stress with the fit. All supported models and all library cards agree to better than 0.1 %.
- **Library:** 10 materials (natural rubber, silicones, TPU, foam, hydrogel) with source, licence and data quality grade. See [library/](library/).
- **MCP server:** `search_materials`, `get_card`, `fit_curves`, `export_card`, `check_stability` (`pip install -e ".[mcp]"`, then run `elastocard-mcp` over stdio).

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
- **Cards are tested, not just written.** Parameter conventions differ between codes, for example the factor 2 in Neo-Hookean or the scaling of Ogden μ. Every exporter has a round-trip test that recomputes the stress from the card with the target code's own energy formula, and the CalculiX cards are run in CalculiX itself.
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

## Verification status of the export formats

| Format | Status | Basis |
|---|---|---|
| CalculiX | run-checked | one-element runs in CalculiX 2.24 agree with the fit to < 1e-3 (manual v2.21, sec. 7.73) |
| Ansys MAPDL | manual-checked | TBDATA orders and energy formulas read from the 2025 R2 Material and Theory References. The Theory Reference gives 19/7050 for the 4th Arruda-Boyce coefficient (others: 19/7000); the stress difference is < 0.2 % for λL ≥ 2, λ ≤ 4. `TB,PRONY` data order not yet confirmed |
| COMSOL | manual-checked | parameter names from the 6.3 documentation; Ogden normalization from COMSOL's own published stress formula. Viscoelastic branch convention not yet confirmed |
| Abaqus | **unverified** | syntax identical to the run-checked CalculiX card (CalculiX follows Abaqus), but no Abaqus manual or licence was available to us |
| LS-DYNA | **unverified** | `*MAT_077_H` card layout confirmed from an LS-DYNA training document; the Ogden μ normalization of `*MAT_077_O` and the viscoelastic cards could not be checked against the manual |
| FEBio | **format checked against manual, not run** | XML tags from the FEBio 3.4 user manual; FEBio was not available to run (no public binary without registration, no compiler for a source build here) |

If you have Abaqus, LS-DYNA or FEBio, running `elastocard export <format> --entry natural-rubber-treloar-1944` through a one-element test and reporting the result is the most useful contribution right now.

## Status
v0.1: fitting, Prony series, Drucker stability, per-mode errors, CSV input, exporters for six codes, CalculiX checks, the library with fitted cards, and the MCP server all work. Not in v0.1: compressible foams (hyperfoam), anisotropy, Mullins effect. See [CHANGELOG.md](CHANGELOG.md).

## Licence and citation
Code: Apache-2.0. Library data: from the original authors under their licences (CC BY 4.0; the NIST foam entry under the NIST data licence, public domain in the US); each entry contains the required attribution. If you use a library entry, please cite the original dataset given in that entry.

<!-- mcp-name: io.github.AghHossein/elastocard -->
