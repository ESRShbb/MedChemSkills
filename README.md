# MedChemSkills

**AI skills for chemistry and life-science research**

English | [简体中文](README.zh-CN.md) | [日本語](README.ja.md)

Screen journal articles, assemble spectrum atlases, analyze activity data and prepare chemical structures and research figures.

Explore [structure–activity relationships with two examples](docs/examples/sar/README.md).

Try the [journal club example](docs/examples/journal-review.md) or [build a two-page spectrum atlas](docs/examples/README.md).

A **skill** gives your AI assistant instructions and tools for a particular task. Install it, then ask for what you need in everyday language.

## PyMOL gallery

| Protein kinase · ATP | EGFR · erlotinib |
| --- | --- |
| [![Protein kinase · ATP](docs/gallery/1atp/preview.jpg)](docs/gallery/1atp/README.md) | [![EGFR · erlotinib](docs/gallery/1m17/preview.jpg)](docs/gallery/1m17/README.md) |
| **Mouse c-Abl · imatinib** | **VHL · MZ1 · BRD4 BD2** |
| [![Mouse c-Abl · imatinib](docs/gallery/1iep/preview.jpg)](docs/gallery/1iep/README.md) | [![VHL · MZ1 · BRD4 BD2](docs/gallery/5t35/preview.jpg)](docs/gallery/5t35/README.md) |

[Browse all four examples: ATP, EGFR, Abl and the VHL ternary complex](docs/gallery/README.md) · [Ligand interactions: literature versus geometry candidates](docs/gallery/contacts/README.md)

## What can I do with these skills?

| Skill | What it helps with |
| --- | --- |
| [Structure–activity relationships](skills/medchem-sar-analysis/SKILL.md) | Compare matched substitutions, find reversals across backgrounds and check a design hypothesis or history. |
| [Journal seminar](skills/medchem-journal-seminar/SKILL.md) | Screen papers by date and research interest, then trace a full-text review to the figures and tables. |
| [Spectrum atlas](skills/spectrum-atlas/SKILL.md) | Turn reviewed images into a Word atlas and check page order, captions, duplicates and cropping. |
| [NMR data](skills/nmr-processing/SKILL.md) | Find NMR files, export Mnova spectra and assist with processing and review. |
| [IC50 data](skills/prism-ic50-analysis/SKILL.md) | Extract Prism data, organize existing fit results and summarize reviewed IC50 values. |
| [Compound characterization](skills/characterization-curation/SKILL.md) | Organize NMR, IR, HRMS and HPLC information, with sources and missing items. |
| [Chemical structures and reactions](skills/chemdraw-ole/SKILL.md) | Draw with ChemDraw and place editable structures in Word. |
| [Figure review](skills/scientific-figure-format/SKILL.md) | Check labels, font sizes, layout and correspondence between panels. |
| [Illustrator figures](skills/illustrator-scientific-figure/SKILL.md) | Assemble, edit and export editable scientific figures. |
| [PyMOL structure figures](skills/pymol-figure/SKILL.md) | Render protein and ligand views, export transparent PNGs and reopen the editable scene. |

## How do I install them?

Use an AI assistant that can read files and run programs on your computer. Copy this message into it:

```text
Install the scientific skills from this repository:
https://github.com/ESRShbb/MedChemSkills

Choose the installation location for the AI tool I am using.
Include each skill's scripts and reference files, and tell me what you installed.
```

You can also ask for just one skill, such as NMR. For manual installation, see the [installation guide](INSTALLATION.md#english).

## What do I say after installing?

Tell the AI where your files are and what you want:

- Which changes improve activity in this series? Show the strongest counterexample and the source rows.
- Screen a week of JMC articles for binding selectivity and give me a reading list.
- Build a Word atlas from these spectra, one per page. Flag duplicates.
- “Export the proton and carbon spectra in this Mnova file as images.”
- “Organize the IC50 results in this Prism file.”
- “Put these compounds' characterization data in a table and flag anything missing.”
- “Draw this reaction in ChemDraw and put it in Word so I can still edit it.”
- “Check this figure's labels and layout, and show me what needs fixing.”
- “Arrange these panels in Illustrator and save an editable version and a PDF.”
- “Show this ligand in its protein pocket and give me an overview, a close-up and the editable PyMOL session.”

## What do I need?

- An AI assistant with access to your local files and programs.
- The software for your task, installed and licensed separately: Mnova, Prism, ChemDraw, Word or Illustrator. Most included software-control helpers are for Windows. For structure figures, Open-Source PyMOL is supported.

You only need the applications relevant to your task. The AI can consult the [installation guide](INSTALLATION.md#english) for Python and other setup details.

[Developer guide](DEVELOPMENT.md) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [MIT License](LICENSE)
