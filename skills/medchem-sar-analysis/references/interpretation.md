# Review a local SAR result

## Establish the comparison

Structure mapping precedes interpretation. The default groups identical RDKit Murcko scaffolds and aligns substituents by R-group decomposition. A numbered core constrains attachment points. Check reconstruction and the highlighted atoms against the input. Alternative embeddings, symmetry, new rings and unspecified stereochemistry can change the interpretation. Reassembly checks identity, not unique numbering. With automatic grouping a supplemental single non-ring single-bond cut accepts a common context of at least three heavy atoms and a variable side at most one third of the molecule. This is a limited matched-pair search. MultiSite records are excluded from single-edit trends. One variable region can still contain multiple chemical changes.

Review the measured endpoint, units, conditions and QC together. pActivity = 9 − log10(value in nM). For A → B, Δp = pB − pA and fold = A/B. A larger pCC50 can mean greater toxicity. For linear readouts Δ = B − A, in percentage points for %. Repeats use the mean of scores (geometric mean concentration) and sample SD on that scale. Combined SD is the root sum of squares assuming independent errors. It is a descriptive flag. A missing SD or reported error field does not establish precision. A bounded measurement supports at most an inequality. Read the qualifiers with min_fold or max_fold. A measured detection limit is never an exact potency.

## Ask what transfers

- Exploratory. Examine Trends separately by panel, core, site and directed substitution. Inspect supporting and opposing IDs and close analogues outside the chosen map. For a reversal, identify the other structural change. Look at MW, cLogP, TPSA and H-bond changes as covariates. Calculated properties alone cannot identify solubility, permeability or a binding mechanism.
- Hypothesis. Pairs, Trends, Reversals and Unpaired focus on the anchor edit. The anchor is not independent evidence. Read supports or opposes as the observed direction for exact scores outside the requested minimum and repeat spread. Bounds, ties and smaller changes remain unresolved. Recheck all flags before generalizing. Use other backgrounds, including failures. No formal hypothesis test is performed.
- Retrospective. History follows the supplied order. Check shared panels, concurrent changes and unmatched steps before attributing effects. Use design records for historical intent. Do not invent chronology from IDs or activity.

## Check alternatives

Reversals lists exact, opposite score directions for the same pair and endpoint in separate panels. Even small differences can reverse sign. Inspect error and original conditions before interpreting a target preference. No activities are pooled across panels.

Cliffs screen exact concentrations for Morgan radius 2, 2048-bit chiral Tanimoto ≥ 0.65 and absolute Δp ≥ 1 by default. They can cross scaffolds and include multiple edits. Inspect curve quality and repeatability first. Cycles compare a double change AB with its two single changes. Residual = pAB − pA − pB + pBase. Its sign depends on orientation. The additive nM value is a reference calculation. Compare the residual with measurement uncertainty and inspect all four structures. Gaps nominate missing fourth measurements, including censored corners. Check synthetic feasibility and assay suitability separately.

Selectivity reports an explicitly requested off/on concentration ratio for comparable endpoints. Objectives marks nondominated compounds among complete exact cases only. Neither resolves uncertainty. Read Cliffs, Cycles, Gaps, Selectivity and Objectives as context across the complete dataset in every mode.

## Synthetic example

In [the teaching series](../assets/example.csv), O-methylation improves the IC50 concentration ratio tenfold for A → B but shifts 20 to 50 nM for C → D in the fluoro background. The additive reference for D is 2 nM. Observed D is 25 times higher. E is bounded. Rechecking the four exact measurements and obtaining a resolved result for E would test reproducibility and transfer to the chloro background. This example illustrates reasoning with simulated data only.
