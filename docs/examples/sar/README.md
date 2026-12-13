# From a series to a defensible SAR statement

[Skill](../../../skills/medchem-sar-analysis/SKILL.md) · [Input specifications](../../../skills/medchem-sar-analysis/references/input.md) · [Interpretation](../../../skills/medchem-sar-analysis/references/interpretation.md)

## Does an edit transfer to another background?

![Simulated pair with aligned structures and highlighted methyl substitution](explorer.png)

Run from the repository root with Python 3.10–3.13 in a fresh environment. Each command needs a new output directory.

~~~sh
python -m pip install -r skills/medchem-sar-analysis/requirements.txt
python -B skills/medchem-sar-analysis/scripts/sar.py skills/medchem-sar-analysis/assets/example.csv --config skills/medchem-sar-analysis/assets/exploratory.json --out explore
python -B skills/medchem-sar-analysis/scripts/sar.py skills/medchem-sar-analysis/assets/example.csv --config skills/medchem-sar-analysis/assets/hypothesis.json --out hypothesis
python -B skills/medchem-sar-analysis/scripts/sar.py skills/medchem-sar-analysis/assets/example.csv --config skills/medchem-sar-analysis/assets/retrospective.json --out history
~~~

Open explorer.html locally. Choose R1 and compare A → B with C → D. Check the same records in sar.xlsx. These are **simulated** IC50 values.

| Background | O-methylation | IC50 in nM | Interpretation |
| --- | --- | --- | --- |
| H | A → B | 100 → 10 | 10-fold lower |
| F | C → D | 20 → 50 | 2.5-fold higher |
| Cl | E → F | >500 → 80 | More than 6.25-fold lower, exact effect unknown |

The fluoro background reverses the direction. Under simple log additivity, D would be 2 nM. The simulated value is 50 nM. Check the four measurements together before attributing this difference to a structural interaction. Resolving E would complete the chloro comparison.

The hypothesis run tests the direction defined by A → B, with a 0.3 log-unit minimum. C → D opposes it. E → F stays unresolved for exact scoring. In History, B → C changes two regions. It cannot isolate the effect of one substituent.

## Does fluorination affect every isoform in the same direction?

~~~sh
python -B skills/medchem-sar-analysis/scripts/sar.py docs/examples/sar/activities.csv --config docs/examples/sar/review.json --out isoforms
~~~

This worked example uses 20 published inhibition constants, four structures and five separate assay panels. Select compound 8, then compare 4 → 8. The change replaces a para H with F on the pendant phenyl ring.

| Isoform | Ki of 4 (nM) | Ki of 8 (nM) | Ratio 4/8 | CSV records |
| --- | ---: | ---: | ---: | --- |
| hCA I | 65.7 | 78.7 | 0.835 | 2, 17 |
| hCA II | 76.8 | 6.1 | 12.59 | 3, 18 |
| hCA IV | 4520 | 5.4 | 837.04 | 4, 19 |
| hCA IX | 97.2 | 39.1 | 2.49 | 5, 20 |
| hCA XII | 58.1 | 8.7 | 6.68 | 6, 21 |

The largest decrease in Ki is for hCA IV. The reported value for hCA I moves in the opposite direction. Check Reversals and the original error terms. A point-estimate change does not establish significance or identify a binding mechanism. Only one structural background is represented. The stereocenter was left unspecified as drawn. Review the symmetry flags before interpreting the site assignment.

The [configuration](review.json) illustrates a possible preference for stronger IV inhibition and weaker I inhibition. Under those objectives 7 and 8 are nondominated. Compound 8 has the lower IV Ki, while 7 has the higher I Ki. The calculated I/IV ratios are 12.86 for 7 and 14.57 for 8. These objectives were chosen for demonstration. Verify identity, repeat variability and matched measurements before selecting a lead.

### Attribution

[Angeli et al., *p-Aminobenzene-Sulfonamide Derivatives of Substituted Pyrimidines as Human Carbonic Anhydrase Inhibitors*, Int. J. Mol. Sci. 2026, 27, 2725](https://doi.org/10.3390/ijms27062725). © 2026 the authors, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Full text](https://pmc.ncbi.nlm.nih.gov/articles/PMC13026987/). The [adapted CSV](activities.csv) contains SMILES transcribed from Scheme 1 and selected Table 1 entries rearranged as rows, with reported plus/minus terms in a separate error column. The CSV retains CC BY 4.0. Ratios and commentary are calculated here. This is an illustrative source check, not a blinded benchmark.
