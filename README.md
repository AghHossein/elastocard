# elastocard

**Material cards for rubbers, silicones, foams and gels, from test curves to a checked FE input.**

elastocard fits hyperelastic and viscoelastic models to your stress–strain data and checks that the fit is stable. It then writes the material card for your FE code. It ships with a small library of openly licensed test data, and an AI agent can drive it through an MCP server.

- **Fit:** Neo-Hookean, Mooney-Rivlin (2/3/5), Yeoh, Ogden (N = 1–3), Arruda-Boyce, Gent; Hyperfoam (N = 1–3) for compressible foams. Prony series for relaxation. One or several test modes: uniaxial (tension and compression), equibiaxial, pure shear. With several models, one rule picks the card: the fewest parameters within 10 % of the best error among fits that are stable, well-conditioned (no cancelling terms, no parameter on its fit bound) and match the data's initial stiffness to 15 % (a Neo-Hookean fit to the points with stretch 0.8–1.3). When no fit qualifies, there is no recommended card and each fit says why.
- **Input checks:** percent strain given as stretch, compression entered as positive stress, true instead of nominal stress, mixed stress units, decimal commas: each is converted, flagged or refused with a message saying what to fix. One thing cannot be detected: true stress given as nominal. Flexible models fit both equally well (true stress of an Ogden material, sigma = lambda P, is again Ogden-like), so the fit error gives no signal and the moduli come out too high. Say which it is with a `true stress` / `nominal stress` CSV header, `--stress`, or `stress_measure`.
- **Check:** error per test mode, and Drucker stability over stretch 0.1–10 in all three modes, not only where you have data. When a fit rests on a single mode, elastocard shows how far models that fit it about equally well differ in the other modes, and names the one extra test that separates them most. For Treloar's natural rubber with only the uniaxial curve: "equibiaxial at stretch 1.5: 0.36 to 5.3 MPa depending on the model" (measured: 0.55). This is the range of the models compared, not a bound.
- **Export:** Abaqus (`*HYPERELASTIC`, `*HYPERFOAM`, `*VISCOELASTIC`), Ansys MAPDL (`TB,HYPER`, `TB,PRONY`), COMSOL (parameter file with unit tags), LS-DYNA (`*MAT_HYPERELASTIC_RUBBER`, `*MAT_OGDEN_RUBBER`), CalculiX, FEBio. Each card header names the manual section it follows, the conversion applied, the units, the Drucker-stable range and how far the format has been verified (table below).
- **Verify:** for CalculiX, `elastocard check` runs the exported card on one element (uniaxial, equibiaxial, pure shear; tension and compression) and compares the stress with the fit. All supported models and all library cards agree to better than 0.1 %.
- **Library:** 30 entries from five open datasets (natural rubber, silicones, TPU, two foams, hydrogel) with source, licence and data quality grade, installed with the package. See [library/](https://github.com/AghHossein/elastocard/tree/main/library/).
- **MCP server:** `search_materials`, `get_card`, `fit_curves`, `export_card`, `check_stability` (`pip install "elastocard[mcp]"`, then run `elastocard-mcp` over stdio).

Apache-2.0. Python ≥ 3.10. The core needs only numpy and scipy.

## 30-second example

```bash
pip install "elastocard[library]"
```

```python
from elastocard import TestCurve, fit
from elastocard.library import load_entry

# Treloar's classic natural-rubber data (ships with the package): uniaxial, equibiaxial and pure shear
d = load_entry("natural-rubber-treloar-1944")
curves = [TestCurve(t["mode"], t["stretch"], t["stress"]) for t in d["tests"]]

res = fit(curves, "ogden3")
print(res.summary())
```

```
Ogden N=3: mu1 = 0.00843544, alpha1 = -2.11006, mu2 = 0.371542, alpha2 = 1.6508, mu3 = 0.000607157, alpha3 = 5.7874
  initial shear modulus mu0 = 0.380584
  errors relative to each curve's maximum stress
  uniaxial     n= 13  rms err   1.39 %  max   2.85 %  R2 0.99765
  equibiaxial  n= 13  rms err   0.77 %  max   1.57 %  R2 0.99936
  pure_shear   n= 13  rms err   0.85 %  max   1.99 %  R2 0.99927
Drucker stability, ogden3, stretch 0.1-10:
  uniaxial    : stable over the whole range
  equibiaxial : stable over the whole range
  pure_shear  : stable over the whole range
```

The same fit from the command line works on your own CSV files. Each file has two columns: stretch or strain, then stress. A header such as `strain,nominal_stress_MPa` tells elastocard what the columns are (strain, strain in %, stretch; true or nominal stress; the unit); without one, use `--x` and `--stress`. The example files ship with the repository:

```bash
elastocard fit uniaxial:examples/data/dragon_skin_30_tension.csv uniaxial:examples/data/dragon_skin_30_compression.csv -m all
```

With `-m all`, every model is fitted and compared on error and stability, and the recommended one is marked. Errors are relative to each curve's maximum stress (`--error relative` gives pointwise errors).

## Remote MCP server (no install)

`elastocard-mcp --http` serves the same tools over streamable HTTP at `/mcp`, and as plain JSON at `/api/v1/<tool>`, so an agent can connect by URL. `deploy/hf-space/` builds it as a Docker container (for example a free Hugging Face Space). The hosted server has limits that keep it light: 6 curves of 200 points and 10 s per fit, and 30 requests per minute per client. Installed locally, there are no limits.

**Privacy.** The hosted server keeps anonymous, aggregate counters only: per day, the number of calls and errors per tool, and which known MCP client connected (a fixed label such as "claude" or "cursor"; any other client name counts as "other", so no text chosen by a client is ever stored or shown). It stores no IP addresses, no request contents and no results. The counts are public at `/stats`. The rate limiter holds a salted hash of the caller's address in memory for one minute and never writes it anywhere. **The pip package has no telemetry**: installed locally, elastocard sends nothing and records nothing.

## Why another fitting tool?
- **Stability is checked, not assumed.** A Mooney-Rivlin or Ogden fit that looks good on uniaxial data can turn unstable in biaxial or shear loading, and your FE run then fails or gives nonsense far from the test data. elastocard checks the Drucker condition over a wide stretch range in all three modes. When the best fit is unstable, it reports this and prefers a stable fit.
- **Cards are tested, not just written.** Parameter conventions differ between codes, for example the factor 2 in Neo-Hookean or the scaling of Ogden μ. Every exporter has a round-trip test that recomputes the stress from the card with the target code's own energy formula, and the CalculiX cards are run in CalculiX itself.
- **Open data with a paper trail.** Every library entry records where the numbers came from, under which licence, and exactly how the raw data was processed.
- **Built for agents.** The functions are small and typed, and the MCP tool descriptions are written so an AI assistant can find a material, fit your data and hand you a card without guessing.

## Library

| Material | Class | Grade | Data |
|---|---|---|---|
| Natural rubber (Treloar 1944) | natural rubber | A | uniaxial, equibiaxial, pure shear |
| Ecoflex 00-20/00-30/00-50, Dragon Skin 20/30, Mold Star 30, Mold Max 14NV (Roels et al.) | silicone | B | uniaxial tension + compression, replicates, 3 h compression relaxation |
| Ecoflex 00-30/00-50, Dragon Skin 10 Medium/30, Mold Star 15/30, Smooth-Sil 960 (Bernat et al.) | silicone | B | uniaxial tension, replicates |
| Ecoflex 00-10/00-20/00-30/00-45/00-50, Dragon Skin 10/20/30 (Clemente et al.) | silicone | C | uniaxial tension + compression (averages) |
| Ecoflex 00-30 with carbonyl iron, two filler contents (Bernat et al.) | magnetorheological elastomer | C | uniaxial tension |
| Filaflex 60A, NinjaTek Cheetah | TPU | B | uniaxial tension + compression, replicates, relaxation |
| Open-cell PU foam, 10 PPI; vinyl nitrile foam VN600 (NIST) | foam | C | uniaxial compression, loading/unloading |
| Freeze–thaw PVA hydrogel | hydrogel | C | compression + stress relaxation |

- **Grade A:** three deformation modes on one material.
- **Grade B:** one mode, with replicate specimens.
- **Grade C:** one mode, with caveats. Read the entry before use.

All data is CC BY 4.0 (the NIST foam: NIST data licence), from the sources listed in [docs/datasets.md](https://github.com/AghHossein/elastocard/blob/main/docs/datasets.md). Product names only identify the tested material. They imply no endorsement by the manufacturer and no affiliation with it. Batch, cure and test rate change the result, so treat each card as "this lab, this batch" and use your own tests for design decisions. The library shows how large this is: for the same grade, the initial shear modulus differs between labs by up to about 1.6x (Ecoflex 00-30: 0.035–0.054 MPa in three labs; Dragon Skin 30: 0.28–0.46 MPa). Entries whose tension and compression data give inconsistent moduli (most Clemente et al. entries) have separate tension and compression cards instead of one joint card.

**Contributing data:** if you have openly licensed curves (CC BY or CC0), open an issue or a pull request following [library/README.md](https://github.com/AghHossein/elastocard/blob/main/library/README.md).

## Verification status of the export formats

| Format | Status | Basis |
|---|---|---|
| CalculiX | run-checked | one-element runs in CalculiX 2.24 agree with the fit to < 1e-3 (manual v2.21, sec. 7.73; `*HYPERFOAM` sec. 7.74). Use 2.24 for foam cards: Ubuntu's packaged 2.21 stopped without a message on a one-term `*HYPERFOAM` card in our tests |
| Ansys MAPDL | manual-checked | TBDATA orders and energy formulas (incl. `TB,HYPER,,,,FOAM`) read from the 2025 R2 Material and Theory References. The Theory Reference gives 19/7050 for the 4th Arruda-Boyce coefficient (others: 19/7000); the stress difference is < 0.2 % for λL ≥ 2, λ ≤ 4. `TB,PRONY` data order (a_i, τ_i, relative to the instantaneous moduli) confirmed |
| COMSOL | manual-checked | parameter names and Storakers foam form from the 6.3 documentation; Ogden normalization from COMSOL's own published stress formula. Viscoelastic branches: the parent material is the long-term response, energy factors β_m = g_m/g_∞ (confirmed) |
| Abaqus | **unverified** | syntax identical to the run-checked CalculiX card (CalculiX follows Abaqus), but no Abaqus manual or licence was available to us |
| LS-DYNA | **unverified** | `*MAT_077_H` card layout confirmed from an LS-DYNA training document; the Ogden μ normalization of `*MAT_077_O` and the viscoelastic cards could not be checked against the manual. Fields are 10 characters wide: the exporter re-reads its rounded values and warns in the header if the stress changes by more than 1e-4. No foam card |
| FEBio | **format checked against manual, not run** | XML tags from the FEBio 3.4 user manual; FEBio was not available to run (no public binary without registration, no compiler for a source build here). No foam card |

If you have Abaqus, LS-DYNA or FEBio, running `elastocard export <format> --entry natural-rubber-treloar-1944` through a one-element test and reporting the result is the most useful contribution right now.

## Status
v0.1.0 (first public release): fitting incl. hyperfoam, Prony series, Drucker stability, per-mode errors, input checks, exporters for six codes, CalculiX checks, the 30-entry library with fitted cards, and the MCP server all work. Not included: anisotropy, Mullins effect, hysteresis. See [CHANGELOG.md](https://github.com/AghHossein/elastocard/blob/main/CHANGELOG.md).

## Licence and citation
Code: Apache-2.0. Library data: from the original authors under their licences (CC BY 4.0; the NIST foam entry under the NIST data licence, public domain in the US); each entry contains the required attribution. If you use a library entry, please cite the original dataset given in that entry.

<!-- mcp-name: io.github.AghHossein/elastocard -->
