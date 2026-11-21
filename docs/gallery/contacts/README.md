# Ligand–protein interactions | 配体互作图

![Three ways to view EGFR and erlotinib](egfr-comparison.png)

The pocket image at left locates the drug. The middle panel displays a literature-supported contact; the right panel shows **only a subset of software candidates**, using the same intact experimental structure. Gray leaders label residues; they are not interaction lines. Hydrophobic candidates are shown as sticks without dashes.

## EGFR and erlotinib (1M17)

| Question | What the evidence shows |
| --- | --- |
| What contact did the structural paper describe? | The quinazoline N1 accepts a hydrogen bond from the Met769 backbone amide. Original authors: [Stamos et al.](https://doi.org/10.1074/jbc.M207135200); the original binding-mode panel is reproduced with caption in [Roskoski, Fig. 5](https://doi.org/10.1016/j.bbrc.2004.04.150). |
| Which deposited atoms are these? | In the [1M17 coordinates](https://www.rcsb.org/structure/1M17), drug ring position N1 is **atom N2** of `AQ4 A 999` (serial 2536). The protein endpoint is the **N** of `MET A 769` (serial 753). The measured heavy-atom separation is **2.70 Å**. The deposited atom named `N1` is not this endpoint. |
| What did the checked candidate run report? | ProLIF 2.2.3 returned eight hydrophobic atom-pair matches; seven mapped unambiguously for drawing. One involving an alternate atom of Asp831 was retained but excluded. It did **not** report the literature hydrogen bond under the recorded rules and receptor conformer A. Leu764 and Lys721 are displayed as representative hydrophobic neighbors. This miss does not negate the literature contact. |
| Why not use the PLIP result for Met769? | In the tested PLIP 3.0.1/Open Babel analysis the assigned ligand InChIKey differed from the CCD. Its proposed contact to the Met769 **carbonyl O** (3.63 Å) also has a different protein atom and donor direction. The entire PLIP run was excluded from the example, not counted as a recovered literature contact. |

[Specified contact PNG](1m17/literature.png) · [Candidate PNG](1m17/candidate.png) · [Full candidate table](1m17/candidates.tsv) · [Displayed atom record](1m17/literature-displayed.json)

## Other test cases

| Example | Depicted subset | Full results |
| --- | --- | --- |
| [Mouse c-Abl and imatinib, 1IEP](https://www.rcsb.org/structure/1IEP) | Two candidate H-bonds (Glu286, Thr315), plus a hydrophobic neighbor (Leu370). | [Figure](1iep/candidate.png) · [38 atom/group candidates](1iep/candidates.tsv) |
| [VHL–MZ1–BRD4 BD2, 5T35](https://www.rcsb.org/structure/5T35) | Protein chains are identified on every label. The Tyr98 (D) aromatic contact uses ring centers, not an invented atom pair. | [Figure](5t35/candidate.png) · [VHL D: 24](5t35/chain-D.tsv) · [BRD4 A: 15](5t35/chain-A.tsv) |

The numbers count detector matches, including multiple atom pairs for one residue. All three ProLIF runs rebuilt ligand chemistry from CCD bonds/charges, matched the full reference InChIKey, and checked mapped geometric distances against original coordinates. These checks do not determine actual protonation or binding energetics. [Workflow and reproduction commands](../../../skills/pymol-figure/references/contacts.md) · [Example configs](../../../skills/pymol-figure/examples/contacts)
