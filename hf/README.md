---
pretty_name: elastocard material library (elastomers, foams, gels)
license: other
license_name: mixed-cc-by-4.0-and-nist
license_link: LICENSE
language:
  - en
tags:
  - materials-science
  - mechanics
  - hyperelasticity
  - rubber
  - silicone
  - finite-element
  - tabular
size_categories:
  - n<1K
configs:
  - config_name: default
    data_files:
      - split: train
        path: data/entries.jsonl
---

# elastocard material library

Stress–strain test data for 30 soft materials (natural rubber, 22 silicones, 2 magnetorheological elastomers, 2 TPUs, 2 foams, 1 hydrogel), re-sampled from openly licensed datasets, with fitted hyperelastic material cards, Drucker stability ranges and scalar properties (density, Shore hardness, stretch and stress at break).

It is the data side of [elastocard](https://github.com/AghHossein/elastocard), an open-source Python package and MCP server that turns test curves into checked material cards for Abaqus, Ansys, COMSOL, LS-DYNA, CalculiX and FEBio.

## Structure

One row per material entry, in `data/entries.jsonl`:

| column | content |
|---|---|
| `id`, `name`, `material_class`, `grade` | identity and data-quality grade (A: three deformation modes; B: uniaxial with replicates; C: see caveats) |
| `compressible` | true for foams (use a hyperfoam model) |
| `modes` | test modes present (uniaxial includes compression as stretch < 1) |
| `licence`, `attribution`, `citation`, `doi` | the source dataset and the attribution you must keep |
| `entry_json` | the complete entry as JSON: test curves (stretch, nominal stress in MPa, scatter), relaxation curves, properties, processing steps, caveats and fitted cards |

The same entries are installed with the Python package (`elastocard.library`) and are documented in the [library README](https://github.com/AghHossein/elastocard/tree/main/library).

## Licence and attribution

Each entry comes from one published dataset and keeps that dataset's licence: 29 entries are CC BY 4.0, and 1 (the NIST vinyl-nitrile foam) is NIST data, which is not subject to copyright in the US, with attribution and a notice of changes requested. The `attribution` column gives the text to keep when you reuse an entry. Product names only identify the tested material; they imply no endorsement by, or affiliation with, the maker. Datasheet values in `properties` are the makers' published typical values (facts with a reference and retrieval date).

## Processing

Every change to the raw data (offset removal, averaging over specimens, re-sampling, unit conversion, true-to-nominal stress) is listed in each entry's `processing` block. The raw files are not redistributed; `library/tools/build_entries.py` in the repository rebuilds every entry from the original downloads.

## Limitations

One lab, one batch and one rate per entry. Grade B and C entries constrain uniaxial loading only. Read each entry's `caveats` before use. Lab-to-lab scatter for the same product is about 30 % in the 20 % secant modulus.

## Citation

Cite the original dataset of each entry you use (column `citation`), and elastocard itself (see `CITATION.cff` in the repository).
