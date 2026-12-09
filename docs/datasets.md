# Openly licensed stress-strain datasets for elastomers, foams and gels

Compiled 9 Dec 2026 for the elastocard library (v0.1), extended the same day for v0.2. Rules:
- Only sources with a clear open licence (CC-BY, CC0, US-government public domain, or equivalent) are used.
- Anything with an unclear licence, a share-alike database licence, or missing test geometry is listed under "Not used", with the reason.
- Licences were read on the repository record itself (Zenodo API `metadata.license`, the DaRUS dataset licence field, or the dataset's README).

## Used

| # | Dataset | Materials | Test modes | Licence | Link | Library entries |
|---|---|---|---|---|---|---|
| 1 | Holthusen, Flaschel, Martonová, Kuhl (2026). *Benchmarking data-driven material models on the classic Treloar dataset (source code and results).* Values are those of Treloar, L.R.G. (1944), *Trans. Faraday Soc.* 40, 59–70. | Vulcanised natural rubber (8 % sulphur) | uniaxial, equibiaxial, pure shear (nominal stress) | CC-BY-4.0 (Zenodo record). The 1944 paper itself is under publisher copyright; we reuse only the measured values, as redistributed under CC-BY. | https://doi.org/10.5281/zenodo.21915635 | `natural-rubber-treloar-1944` |
| 2 | Roels, Costa Cornellà, Brancart (2025). *A standardized elastomer characterization framework for soft robotics – accompanying dataset.* Paper: *Adv. Intell. Syst.* 2025, doi:10.1002/aisy.202500699 (CC-BY-4.0). | Dragon Skin 20/30, Ecoflex 00-20/30/50, Mold Max 14NV, Mold Star 30 (Smooth-On silicones); Filaflex 60A, NinjaTek Cheetah (TPU filaments); FsCO-BMI689 (bio-based network) | uniaxial tension (to failure), uniaxial compression (to 25 %), stress relaxation in compression, plus DSC/TGA/rheometry | CC-BY-4.0 | https://doi.org/10.5281/zenodo.14983287 | v0.1: `ecoflex-00-30-roels2025`, `dragon-skin-30-roels2025`, `mold-star-30-roels2025`, `mold-max-14nv-roels2025`, `filaflex-60a-roels2025`, `ninjatek-cheetah-roels2025`. v0.2: `ecoflex-00-20-roels2025`, `ecoflex-00-50-roels2025`, `dragon-skin-20-roels2025`, plus a 3 h compression-relaxation curve in all nine entries. FsCO-BMI689 not added (only 2 complete tension records). |
| 3 | Clemente, Lippi (2024). *Stress-strain curves of elastomers with different shore hardness.* MAGNELIQ project (H2020, GA 899285). | Ecoflex 00-10/00-20/00-30/00-45/00-50, Dragon Skin 10/20/30 | uniaxial tension (ISO 37 dumb-bell type 2) and compression (ASTM D575 cylinders), single tests and averages | CC-BY-4.0. The record also asks users to acknowledge MAGNELIQ (H2020, GA 899285); we do so in each entry. | https://doi.org/10.5281/zenodo.13829221 | v0.1: `ecoflex-00-10-clemente2024`. v0.2: `ecoflex-00-20/-30/-45/-50-clemente2024`, `dragon-skin-10/-20/-30-clemente2024`. All grade C: for every grade except Dragon Skin 30, the small-strain modulus in compression is 3–9 times the one in tension, which points to inflated tension strains (see the caveats in each entry). |
| 4 | Ruf, Steeb et al. (2023). *In situ micro-XRCT data set of an open-cell polyurethane foam sample under uniaxial compression load.* DaRUS, University of Stuttgart. | Open-cell reticulated PU foam, 10 PPI, about 25 kg/m³ | uniaxial compression, loading and unloading to 60 %; relaxation holds | CC-BY-4.0 | https://doi.org/10.18419/darus-3010 | `pu-foam-ppi10-ruf2023` |
| 5 | Schelkow, Peyrow Hedayati, Doß, Böhm (2026). *Stress relaxation test dataset of cylindrical PVA gel polymer electrolyte (GPE) samples.* | Freeze–thaw PVA hydrogel (gel polymer electrolyte) | uniaxial compression ramp to 3 mm, then a 30 s relaxation hold; 3 samples × 3 cycles | CC-BY-4.0 | https://doi.org/10.5281/zenodo.21333840 | `pva-hydrogel-schelkow2026` |
| 6 | Bernat, Hein, Gajewski, Marcinkowska (2026). *The dataset of mechanical and magnetic testing of magnetorheological elastomer samples.* National Science Centre Poland, 2024/53/B/ST7/01540. | Ecoflex 00-30, Ecoflex 00-50, Dragon Skin 10M, Dragon Skin 30, Mold Star 15, Mold Star 30, Smooth Sil 960, each unfilled ("pure") and with CIP, SP-3B or Fe₃O₄ filler | uniaxial tension (engineering strain, true stress), 3–7 specimens; B–H curves | CC-BY-4.0 | https://doi.org/10.5281/zenodo.20043176 | v0.2: the 7 unfilled grades (`*-bernat2026`, grade B) and Ecoflex 00-30 + carbonyl iron at content levels 30 and 70 (grade C: content unit not stated; paper under review). True stress converted to nominal assuming incompressibility. |
| 7 | Landauer, Kafka, Moser, Forster (2022). *A Materials Database for Elastomeric Foam Impact Mitigating Materials.* NIST. Paper: *Sci. Data* 10, 356 (2023). | Closed-cell vinyl-nitrile foam (VN600 class); open-cell PU (Poron XRD class) | quasi-static compression with DIC (1e-4 1/s), intermediate rates 1e-2–10 1/s, DMA, micro-CT | NIST data licence (`license.txt`, read 9 Dec 2026): US federal work, not under copyright in the US (17 U.S.C. 105); worldwide royalty-free right to publish, modify and distribute; NIST asks for acknowledgement and a notice of changes. Both are given in the entry. | https://doi.org/10.18434/mds2-2606 | v0.2: `vinyl-nitrile-foam-vn600-nist2022` (3 quasi-static runs on one specimen, nominal geometry). The Poron-class P125 quasi-static files were not added: the load and displacement text files carry no units or headers. |

## Checked for v0.2 and not added

| Dataset | Licence | Link | Why not added |
|---|---|---|---|
| Zenodo 18617429. *Dataset for hyperelastic material parameter identification of a polymer using the VFM and uniaxial tensile tests* (Nowak, Szeptyński, Musiał, Maj, 2026) | CC-BY-4.0 | https://zenodo.org/records/18617429 | The record does not name the material ("a polymer") and the `.npz` arrays carry no units or column labels. An unidentified material is no use in a library. Revisit once the paper appears. |
| Moreno-Mateos, Wiesheier, Steinmann (2025). *Biaxial characterization of soft elastomers* (Elastosil 2:1, 8:5, 1:1; VHB; Sylgard) | CC-BY-4.0 | https://doi.org/10.5281/zenodo.15187640 | Every specimen has a 10 mm pre-cut (fracture study, JMPS 2025), so force/displacement does not describe a homogeneous biaxial state. Using it needs a full-field inverse fit (FE + DIC), which is a possible v0.3 feature, not a library curve. |
| NIST foam dataset, intermediate-rate tests | NIST licence | https://doi.org/10.18434/mds2-2606 | Rate series 1e-2–10 1/s for the vinyl-nitrile foam: useful for rate-dependent foam models, which elastocard does not have yet. Planned with the foam model. |

## Not used (and why)

| Dataset | Reason |
|---|---|
| Wang (2020), PU foam sensor data, Zenodo 4134881 (CC-BY-4.0) | Force–displacement only; specimen geometry is only in the paywalled IEEE paper, so no stress can be computed. |
| Skleničková et al. (2025), aliphatic PU foams, Zenodo 23689334 (CC-BY-4.0) | Tensile file holds summary values (modulus, strength), not curves. |
| Marechal & Lindenroth, *Soft Robotics Materials Database* (GitHub; Zenodo 3931808) | ODbL-1.0 / DbCL-1.0: share-alike for derived databases, which conflicts with an Apache-2.0 library. Could be offered as a separate download with an ODbL notice; the Lead/user decides. |
| HyperData.jl (Treloar, Yohsuke, Meunier, Mai sets) | Licence of the data files not verified. |
| Kawabata et al. (1981), biaxial natural rubber | No openly licensed copy found. |
| Vendor datasheets (Smooth-On and others) | Copyrighted; not reproduced. Product names appear only to identify the tested material. |

## Notes for users of the library
- Product names identify the material that was tested in each study; they imply no endorsement by, and no affiliation with, the manufacturer. Batch, cure and test rate matter: treat every card as "this lab, this batch".
- Lab-to-lab scatter is real: for the same grade, the 20 % secant modulus in tension differs by about 30 % between Roels et al. and Bernat et al. (e.g. Mold Star 30: 0.93 vs 0.63 MPa; Dragon Skin 30: 0.83 vs 0.65 MPa). The library keeps each lab as a separate entry instead of averaging them.
- Every library entry carries the full citation, the licence, the attribution text required by CC-BY, and a `processing` block describing exactly what we changed (averaging, offset removal, down-sampling, unit conversion).
