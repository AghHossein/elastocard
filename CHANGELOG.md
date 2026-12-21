# Changelog

## 0.1.0 (first public release, 2026-12-21)
- hyperfoam N = 1-3 (compressible foams): fit with closed-form free-lateral kinematics, Drucker check incl. a volumetric path, export to Abaqus/CalculiX `*HYPERFOAM`, Ansys `TB,HYPER,,,,FOAM`, COMSOL Storakers (LS-DYNA and FEBio: refused with the reason); CalculiX run-check agrees to ~1e-7
- single-mode data: the spread of comparable models in the untested modes, one line per mode, and the one extra test that separates them most (`mode_spread`; shown by `elastocard fit`, in `Selection.mode_spread` and in the MCP/hosted `fit_curves` answer). Comparable: error at most twice the best or within 2 percentage points, no cancelling terms, at most one parameter per 3 data points, stable in that mode at that stretch
- one model-selection rule for library, CLI and MCP (`fit_and_select`): Drucker-stable on 0.1-10 in all modes, not ill-conditioned (max |mu_i| > 10 mu0 or exponents within 1 %), at most one parameter per 3 data points (others are not fitted), no shape parameter within 1 % of its fit bound, initial shear modulus within 15 % of the data's small-strain modulus (Neo-Hookean fit to 0.8 <= stretch <= 1.3, when at least 4 points lie there; otherwise a warning); recommended = fewest parameters within 10 % / 0.5 point of the best; when nothing qualifies, no recommended card
- input checks: percent strain given as stretch, wrong-signed stress, NaN, preload, true stress (converted to nominal), implausible modulus for a given unit, curves with inconsistent stiffness (mixed units), rms > 20 %; CSV reader with delimiter sniffing, decimal commas, header-driven strain/stretch, stress measure and unit
- default error measure: relative to each curve's maximum stress (`error="absolute"`) everywhere
- export fixes: COMSOL unit tags follow the card's stress unit; COMSOL viscoelastic energy factors are g_m/g_inf; LS-DYNA 10-character fields with maximal digits and a precision self-check; other formats write 15 significant digits; fit warnings copied into the card header; LS-DYNA RO = 0 note and `density`
- verified: Ansys `TB,PRONY` data order and COMSOL viscoelastic convention against the manuals
- library: 30 entries (Roels, Bernat, Clemente silicones; carbonyl-iron MREs; NIST vinyl nitrile foam), all carded; inconsistent tension/compression sets get separate subset cards; library ships inside the package
- CLI and MCP: one-line user errors / `{"error": ...}` results instead of tracebacks; `elastocard check --subset`
- `elastocard check`: bulk modulus also scales with the largest stress on the test paths
- library cards carry the density from the entry's properties (measured before datasheet values; *DENSITY for Abaqus/CalculiX, MP,DENS for Ansys, RO for LS-DYNA; in tonne/mm^3 for the default MPa-mm-s units, left out for other units) and a FAILURE note: the smallest tested stretch at break, else the datasheet elongation at break; CalculiX cards of entries with Prony data are written as the long-term response
- hosted server: `elastocard-mcp --http` (streamable HTTP at /mcp, JSON at /api/v1), limits and rate limit, Docker files for a Hugging Face Space; anonymous aggregate counters at /stats (calls and errors per tool and day, MCP client names; no IPs, no inputs). The pip package has no telemetry

### Earlier development (internal v0.1)
- fit: Neo-Hookean, Mooney-Rivlin 2/3/5, Yeoh, Ogden N=1-3, Arruda-Boyce (5-term), Gent; linear least squares or variable projection with multi-start; per-curve errors; warnings for single-mode fits and ill-conditioned (cancelling) Ogden terms
- Drucker stability on uniaxial, equibiaxial and pure-shear paths for stretch 0.1-10; recommended cards are stable over the whole range
- Prony series fit (NNLS on a log grid, then polished)
- export: Abaqus, CalculiX, Ansys MAPDL, COMSOL, LS-DYNA, FEBio, each with manual reference, conversion, units and verification status in the header
- check: one-element CalculiX runs of exported cards
- library: 10 openly licensed entries, 9 with fitted cards
- MCP server with 5 tools; CLI `elastocard fit | export | check`
