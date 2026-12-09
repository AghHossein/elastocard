# Changelog

## 0.1.0 (unreleased)
- fit: Neo-Hookean, Mooney-Rivlin 2/3/5, Yeoh, Ogden N=1-3, Arruda-Boyce (5-term), Gent; linear least squares or variable projection with multi-start; per-curve errors; warnings for single-mode fits and ill-conditioned (cancelling) Ogden terms
- Drucker stability on uniaxial, equibiaxial and pure-shear paths for stretch 0.1-10; recommended cards are stable over the whole range
- Prony series fit (NNLS on a log grid, then polished)
- export: Abaqus, CalculiX, Ansys MAPDL, COMSOL, LS-DYNA, FEBio, each with manual reference, conversion, units and verification status in the header
- check: one-element CalculiX runs of exported cards
- library: 10 openly licensed entries, 9 with fitted cards
- MCP server with 5 tools; CLI `elastocard fit | export | check`
