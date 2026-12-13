# Validation scope

This page summarizes local observations for the original six workflows (2026-10-15) and the additions of PyMOL, Journal Seminar and Spectrum Atlas. Results apply to the operations and installations described below.

## Portable checks

The original seven workflows include 61 portable script tests: NMR 22, Prism 12, characterization 5, ChemDraw/OLE 7, Illustrator 6 and PyMOL configuration and contact mapping 9. These exercise the functions covered by their fixtures. The figure-format skill is a method and has no script test suite.

Install the [test dependencies](DEVELOPMENT.md) and run `python -B scripts/validate.py` to repeat the package and script checks. CI does not install or run proprietary applications. Passing these tests does not certify spectra, chemical identities, statistical models or final figures.

## Local native and agent observations

Two agent models, Grok and DeepSeek through Pi, exercised representative tasks in a separate project on one Windows computer. Private experimental materials and their output artifacts are intentionally excluded from this repository; the following is a maintainer-reported summary rather than a publicly reproducible native benchmark.

| Skill | Observed locally | Remaining boundary |
| --- | --- | --- |
| NMR | Unchanged export of two selected, manually processed MNOVA pages in MestReNova 16; source hashes preserved and both agents produced identical PNG bytes. | Raw FID processing, integration and assignments were not scientifically validated by this export test. No macOS/Linux launcher is included. `Page.toPixmap(300)` is not a promise of 300 stored DPI. |
| Prism | Supported PZFX XY extraction, reviewed-value arithmetic/geometric summaries and existing-result reading in Prism 8 and 11. | A normalization result page was read differently between versions. Full model provenance, weighting and constraints have not all been verified in the UI. Cross-version unattended new fitting remains unvalidated. |
| Characterization | Source/locator/hash checks and representative IR/HRMS transcription review. | Models can misread handwritten identifiers and numbers. Check the original image. No OCR engine or automatic chemical-identity resolver is bundled. |
| ChemDraw/OLE | Native drawing save/reopen and a five-object Word embedding test, including geometry checks. | PowerPoint OLE has not been tested. Some COM stereochemical readings were unstable; static comparisons alone cannot establish stereochemical equivalence. Defaults are configurable: 10 pt text and 0.04 cm ordinary bond width. |
| Figure format | Agent review of deliberately introduced label and typography problems. | This depends on model judgment and actual rendered inspection, not a deterministic validator. |
| Illustrator | Illustrator 2021 save/reopen, PNG/PDF export and package/embed checks after moving the working package. | Font substitution has not been fully exercised. Discover the installed COM ProgID; an unversioned identifier was unavailable locally. |

## PyMOL: public example on Windows (2026-11-20)

With Python 3.13 and Open-Source PyMOL reporting `3.2.0a`, the capability probe passed. The public 1ATP mmCIF example produced a PSE, transparent 1800 x 1400 overview and site images, a ligand mask, and an SVG composite. In a fresh PyMOL instance both scenes reopened; the structural snapshot (3,084 atoms, one state), overview camera and source hash passed their checks. The composite was visually inspected: the callout locates ATP in the overview and the enlarged panel shows it in its protein context. This example does not annotate contacts or establish interactions.

Five separate native tests passed, covering endpoint ambiguity, rejection of PSE input by the coordinate renderer, failure reporting, and detection of changes to bonds and to a second coordinate state. Run `python -B skills/pymol-figure/scripts/test_render.py` with the PyMOL-enabled interpreter to repeat them. See the [rendering guide](skills/pymol-figure/references/rendering.md) to reproduce the public figure.

The capability probe also passed on Incentive PyMOL 3.1.4.1; the full example was tested on the open-source installation. Existing-PSE visual edits are a guided procedure. Independent-agent execution, other operating systems and opening the same PSE across versions were not tested for this addition.

## Testing on another installation

Choose one representative input for the operation you actually need. Record the installed application/interface, preserve the source, run on a working copy and inspect the saved/reopened native result plus its export. Record technical operation, visual quality and scientific review separately. Expand only after the representative task works.

Cross-machine testing is pending. Do not describe these skills as fully automatic NMR processing, universally portable native drivers or validated unattended curve-fitting software.

## Ligand contact mode (2026-11-21, local)

Verified three single-model deposited PDB files with ProLIF 2.2.3, CCD chemical graphs and full InChIKeys. Four PyMOL scenes were rendered, saved and reopened: EGFR specified and candidate, Abl candidate, and VHL–MZ1–BRD4 candidate. [Comparison, counts and limitations](docs/gallery/contacts/README.md). Four portable contact checks exercise identity/role mapping, positional mismatch, wrong ligand chemistry and ambiguous ligand or chain selection. Automatic cation–pi detection had no positive example in these three structures. Native experiments do not certify arbitrary chemical inputs, water-bridge assignment, or cross-platform operation.

## Journal Seminar and Spectrum Atlas (v0.2.0)

The nine-skill package has 129 portable tests, including 25 for journal screening and export logic and 43 for spectrum assembly and checks. The new tests cover record loss, incompatible priorities, source recovery, ambiguous PDF names, missing evidence, image substitution, blank pages, isolated headers, duplicate images, custom styles and record exclusion from SI. See [examples and reproduction](docs/examples/README.md).

- Journal Seminar. A live Crossref query for JMC on 2015-09-14 returned four records. Europe PMC supplied abstracts and PMIDs, including one successful retry. This exercise did not certify publisher coverage. A separate one-article review used the public paper and supplementary material. The Word, PowerPoint and Excel exports reopened in the respective Windows applications. The summary page and four slides were inspected and the DOI checked in the workbook. The file checks cannot verify interpretation or the completeness of an arbitrary review.
- Spectrum Atlas. Two simulated traces produced two Word pages. After native Word PDF export, both pages passed the structural and layout checks and were inspected visually. This tests document assembly, not spectral assignment. Cropping does not remove embedded data. Synthetic tests run without Office. Native application results are specific to one Windows installation.

## Medicinal Chemistry SAR (v0.3.0)

The ten-skill suite now has 158 portable tests, including 29 SAR tests. Local runs passed on Windows with Python 3.13 and Ubuntu 24.04 under WSL with Python 3.12. The SAR tests cover identity holds, stereochemistry, structure imports, reassembly, component changes, panel isolation, repeat handling, bounds, opposite directions, additivity, multi-objective comparisons, output safety and all three modes.

- [Worked examples](docs/examples/sar/README.md). The simulated series recovered both directions of an edit, the censored comparison and the 2 nM additive reference versus the simulated 50 nM observation. A separate literature exercise checked four transcribed structures and 20 Ki values across five isoforms, including the 4 → 8 reversal. This is a small, non-blinded check. Reported errors were preserved, with no inference of the replicate distribution.
- On one Windows installation Chrome opened the three simulated modes and the literature example offline. Table switching, search, structure display and narrow viewport layout were checked, including exact ID and panel filtering in the literature case. Word opened the simulated exploratory report and exported it to PDF for visual inspection. Excel reopened 16 sheets with six structure images and nine matched effects. These checks do not certify other browsers, renderers or versions.
- The simple CDXML fixture only checks mapped import. Inspect complex structures manually. Reassembly cannot establish a unique attachment map. The single-cut search is limited, and missing condition columns require review. No model performance, mechanism, assay validity or prospective predictive accuracy was tested.
