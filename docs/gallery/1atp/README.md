# MedChemSkills | PyMOL gallery

[Presentation cover (1600 × 900)](showcase.png) · [Protein overview (1200 × 1000)](overview.png) · [Binding site (1200 × 1000)](site.png)

## Before and after: PDB 1ATP

![Default PyMOL view of the full entry and styled overview of chain E and ATP](before-after.png)

[Full comparison](before-after.png) · [Original default rendering](as-loaded.png) · [Original mmCIF used here](https://files.rcsb.org/download/1ATP.cif) · [Classic PDB format](https://files.rcsb.org/download/1ATP.pdb)

**Before:** A fresh Open-Source PyMOL 3.2.0a instance loaded the whole mmCIF with default representations, colors and camera. Only the viewport and ray-traced export size were specified (1800 × 1400). **After:** The skill displays chain E and ATP, rotates the camera, changes colors and adds a transparent surface. The saved session retains all 3,084 loaded atoms. The two panels use different cameras; they are not a structural alignment.

## Individual figures

![Protein overview](overview.png)

![ATP binding site](site.png)

**Source:** [RCSB PDB entry 1ATP](https://www.rcsb.org/structure/1ATP). These are two views of the same experimental structure. Only protein chain E and its ATP are shown. Other components are hidden; no interaction measurements or docking results are depicted.

**Reproduce the molecular views:** Save the [deposited coordinates](https://files.rcsb.org/download/1ATP.cif) as `1ATP.cif` beside the [example configuration](../../../skills/pymol-figure/examples/1atp.json), then follow the [rendering guide](../../../skills/pymol-figure/references/rendering.md). The gallery cards crop and label the rendered PNGs for presentation. The original run used Open-Source PyMOL 3.2.0a.

**中文配文：** 从蛋白整体到 ATP 所在的口袋：MedChemSkills 用同一份公开坐标（PDB 1ATP）生成整体图和局部放大图，并保留可继续编辑的 PyMOL 会话。
