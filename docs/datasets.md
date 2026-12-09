# Openly licensed stress-strain datasets for elastomers, foams and gels

Compiled 9 Dec 2026 for the elastocard library. Rules:
- Only sources with a clear open licence (CC-BY, CC0, or equivalent) are used.
- Anything with an unclear licence, a share-alike database licence, or missing test geometry is listed under "Not used", with the reason.
- Licences were read on the repository record itself (Zenodo API `metadata.license`, the DaRUS dataset licence field, or the dataset's README).

## Used in v0.1

| # | Dataset | Materials | Test modes | Licence | Link | Library entries |
|---|---|---|---|---|---|---|
| 1 | Holthusen, Flaschel, Martonová, Kuhl (2026). *Benchmarking data-driven material models on the classic Treloar dataset (source code and results).* Values are those of Treloar, L.R.G. (1944), *Trans. Faraday Soc.* 40, 59–70. | Vulcanised natural rubber (8 % sulphur) | uniaxial, equibiaxial, pure shear (nominal stress) | CC-BY-4.0 (Zenodo record). The 1944 paper itself is under publisher copyright; we reuse only the measured values, as redistributed under CC-BY. | https://doi.org/10.5281/zenodo.21915635 | `natural-rubber-treloar-1944` |
| 2 | Roels, Costa Cornellà, Brancart (2025). *A standardized elastomer characterization framework for soft robotics – accompanying dataset.* Paper: *Adv. Intell. Syst.* 2025, doi:10.1002/aisy.202500699 (CC-BY-4.0). | Dragon Skin 20/30, Ecoflex 00-20/30/50, Mold Max 14NV, Mold Star 30 (Smooth-On silicones); Filaflex 60A, NinjaTek Cheetah (TPU filaments); FsCO-BMI689 (bio-based network) | uniaxial tension (to failure), uniaxial compression (to 25 %), stress relaxation in compression, plus DSC/TGA/rheometry | CC-BY-4.0 | https://doi.org/10.5281/zenodo.14983287 | `ecoflex-00-30-roels2025`, `dragon-skin-30-roels2025`, `mold-star-30-roels2025`, `mold-max-14nv-roels2025`, `filaflex-60a-roels2025`, `ninjatek-cheetah-roels2025` |
| 3 | Clemente, Lippi (2024). *Stress-strain curves of elastomers with different shore hardness.* MAGNELIQ project (H2020, GA 899285). | Ecoflex 00-10/00-20/00-30/00-45/00-50, Dragon Skin 10/20/30 | uniaxial tension (ISO 37 dumb-bell type 2) and compression (ASTM D575 cylinders), single tests and averages | CC-BY-4.0. The record also asks users to acknowledge MAGNELIQ (H2020, GA 899285); we do so in each entry. | https://doi.org/10.5281/zenodo.13829221 | `ecoflex-00-10-clemente2024` |
| 4 | Ruf, Steeb et al. (2023). *In situ micro-XRCT data set of an open-cell polyurethane foam sample under uniaxial compression load.* DaRUS, University of Stuttgart. | Open-cell reticulated PU foam, 10 PPI, about 25 kg/m³ | uniaxial compression, loading and unloading to 60 %; relaxation holds | CC-BY-4.0 | https://doi.org/10.18419/darus-3010 | `pu-foam-ppi10-ruf2023` |
| 5 | Schelkow, Peyrow Hedayati, Doß, Böhm (2026). *Stress relaxation test dataset of cylindrical PVA gel polymer electrolyte (GPE) samples.* | Freeze–thaw PVA hydrogel (gel polymer electrolyte) | uniaxial compression ramp to 3 mm, then a 30 s relaxation hold; 3 samples × 3 cycles | CC-BY-4.0 | https://doi.org/10.5281/zenodo.21333840 | `pva-hydrogel-schelkow2026` |

## Candidates for v0.2 (licence clear, not processed yet)

| Dataset | Materials | Modes | Licence | Link | Why not in v0.1 |
|---|---|---|---|---|---|
| Roels et al. 2025, stress-relaxation files (80 MB) | same 10 materials | relaxation in compression | CC-BY-4.0 | https://doi.org/10.5281/zenodo.14983287 | Large; adds Prony series to the six silicone/TPU entries. **Recommended next.** |
| Clemente & Lippi 2024, other grades | Ecoflex 00-20/30/45/50, Dragon Skin 10/20/30 | tension + compression | CC-BY-4.0 | https://doi.org/10.5281/zenodo.13829221 | Same grades as Roels: useful as a second lab (lab-to-lab scatter). |
| Bernat, Hein, Gajewski, Marcinkowska (2026). MRE mechanical and magnetic testing | 7 silicones (Ecoflex, Dragon Skin, Mold Star, Smooth Sil 960) with CIP, SP-3B or Fe₃O₄ fillers | tension (true stress vs engineering strain) | CC-BY-4.0 | https://doi.org/10.5281/zenodo.20043176 | Filled (magnetorheological) elastomers; 28 MB; check whether unfilled references are included. |
| Zenodo 18617429. *Dataset for hyperelastic material parameter identification of a polymer using the VFM and uniaxial tensile tests* | "a polymer" (not named in the record) | uniaxial tension + full-field | CC-BY-4.0 | https://zenodo.org/records/18617429 | Material not yet identified. |
| Moreno-Mateos, Wiesheier, Steinmann (2025). *Biaxial characterization of soft elastomers* | Elastosil (2:1, 8:5, 1:1), VHB, Sylgard | equibiaxial with DIC | CC-BY-4.0 | https://doi.org/10.5281/zenodo.15187640 | Every specimen has a 10 mm pre-cut (fracture study), so the field is not homogeneous. Usable only with a full-field inverse fit, not as a homogeneous curve. |

## Not used (and why)

| Dataset | Reason |
|---|---|
| Wang (2020), PU foam sensor data, Zenodo 4134881 (CC-BY-4.0) | Force–displacement only; specimen geometry is only in the paywalled IEEE paper, so no stress can be computed. |
| Skleničková et al. (2025), aliphatic PU foams, Zenodo 23689334 (CC-BY-4.0) | Tensile file holds summary values (modulus, strength), not curves. |
| Marechal & Lindenroth, *Soft Robotics Materials Database* (GitHub; Zenodo 3931808) | ODbL-1.0 / DbCL-1.0: share-alike for derived databases, which conflicts with an Apache-2.0 library. Could be offered as a separate download with an ODbL notice; the Lead/user decides. |
| Landauer et al. (2023), NIST elastomeric foam dataset (*Sci. Data* 10, 356) | Distributed under a NIST licence file that we have not read; left out until it is read. Probably public domain (US government work). **Worth checking: it is the largest open foam dataset.** |
| HyperData.jl (Treloar, Yohsuke, Meunier, Mai sets) | Licence of the data files not verified. |
| Kawabata et al. (1981), biaxial natural rubber | No openly licensed copy found. |
| Vendor datasheets (Smooth-On and others) | Copyrighted; not reproduced. Product names appear only to identify the tested material. |

## Notes for users of the library
- Product names identify the material that was tested in each study; they imply no endorsement by, and no affiliation with, the manufacturer. Batch, cure and test rate matter: treat every card as "this lab, this batch".
- Every library entry carries the full citation, the licence, the attribution text required by CC-BY, and a `processing` block describing exactly what we changed (averaging, offset removal, down-sampling, unit conversion).
