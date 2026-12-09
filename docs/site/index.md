---
title: elastocard
description: Checked material cards for rubbers, silicones, foams and gels. Free and open source.
---

# elastocard

## From rubber test curves to a material card you can trust

You have stress–strain curves for a rubber, a silicone, a foam or a gel, and you need a material card for Abaqus, Ansys, COMSOL, LS-DYNA, CalculiX or FEBio. Usually you fit in one tool and copy the numbers into the input file by hand. Then you find out mid-simulation that the fit goes unstable in biaxial loading, or that the solver reads Mooney-Rivlin parameters differently from the fitter.

elastocard does the whole chain in one place:

1. **Fit:** ten classic hyperelastic models and Prony series, to one or several test modes.
2. **Check:** error per test mode, and Drucker stability from stretch 0.1 to 10 in uniaxial, biaxial and shear loading, including where you have no data.
3. **Export:** the card for your solver, with units and the manual section it follows written in the header.
4. **Verify:** for CalculiX and FEBio, a one-element test runs the card and compares the result with the fit.

It is free (Apache-2.0), runs on plain Python with numpy and scipy, and comes with an open library of test data.

## Open material library
The library holds natural rubber (Treloar's classic three-mode data), common casting silicones (Ecoflex, Dragon Skin, Mold Star, Mold Max), two 3D-printing TPUs, an open-cell polyurethane foam and a PVA hydrogel. All of it is openly licensed. Every entry records its source, its licence, a data-quality grade and every processing step. It is useful for teaching, benchmarking, early design and soft robotics.

## Works with AI assistants
elastocard includes an MCP server, so assistants such as Claude can use it as a tool. You can ask *"find a soft silicone around Shore 00-30 and give me an Abaqus card"*, or *"fit my uniaxial and biaxial CSVs and tell me which model is stable"*. The assistant calls `search_materials`, `fit_curves`, `check_stability` and `export_card`, and gives you the result together with its checks.

## Get started

```bash
pip install elastocard            # once released; for now: pip install -e . from the repository
elastocard fit uniaxial:ut.csv equibiaxial:et.csv -m all
```

[GitHub repository](https://github.com/AghHossein/elastocard) · [Library](https://github.com/AghHossein/elastocard/tree/main/library) · [Data sources](https://github.com/AghHossein/elastocard/blob/main/docs/datasets.md)

## Honest limits
- Fits are only as good as the tests. One uniaxial test does not determine biaxial behaviour. elastocard tells you so, but it cannot invent the missing data.
- Library entries are "one lab, one batch". Use them for early design and learning, and test your own material before you sign anything off.
- v0.1 covers isotropic, incompressible hyperelasticity and linear viscoelasticity (Prony series). Foams appear in the library but need a compressible model, which is planned.

## Who makes it
elastocard is written by a computational mechanics PhD who works on finite-strain instabilities of soft solids. Questions, bug reports and openly licensed data are welcome as GitHub issues.
