# Input rules

Use one record per compound, condition and measurement, or map a wide table. UTF-8 CSV and TSV, values-only XLSX (choose --sheet for multiple sheets), SDF with properties or two-column SMILES files (SMILES then ID, no header) are supported. Store identifiers as plain text, retaining leading zeros. No extraction of structures from images. Confirm drawn structures against the original before accepting them.

- Required identity fields are id and smiles. Use one plain isomeric SMILES per ID, repeated consistently. Duplicate structures with different IDs, mixtures and conflicting identities are held. Resolve salts, aliases, tautomer and sample provenance explicitly. No automatic neutralization or stereo assignment.
- For an external structure file pass --structures file.sdf (unique id property or title) or --structures file.cdxml (one-based structure_index in the activity table, in RDKit parsed order). Check fragment counts, atom labels, connectivity and stereo against the drawing. CDXML support is limited to RDKit-readable molecules. Export a reviewed SDF for complex drawings.
- Long format uses endpoint, value, unit, optional relation (=, <, <=, >, >=), source, error and qc (blank, pass, ok or verified). Combine a qualifier with the value or supply it separately. Preserve the meaning of reported error in source. It is never treated as replicate data. For multiple exact independent determinations provide distinct replicate IDs and replicate_type independent. Review technical repeats and summaries upstream. Unspecified duplicate measurements are held.
- Concentration endpoints IC50, EC50, Ki, Kd, DC50, CC50, GI50 and AC50 accept M, mM, µM, uM, nM or pM. A p prefix denotes negative log10 of molar concentration, with empty unit or log. For percentage endpoints use %. Provide dose for inhibition, degradation, activity, viability, remaining or response. Supply time for DC50, degradation and Dmax. For other linear measurements specify direction higher or lower and a unit. Clean unit spelling and condition labels before running.
- Every combination of endpoint, normalized unit, direction, assay, target, species, cell, time, dose, temperature, batch, plate, protocol, sample_type, conditions, ph, substrate, cofactor, matrix, readout and study defines a panel. Supply relevant context including units as text. Blank fields do not establish comparability. Map other confounders via condition_columns. Unmapped columns are ignored. Use source for the original locator. Review the recognized columns and record counts after import.
- In wide tables IC50_nM and analogous endpoint_unit headers work automatically when value is absent. For custom columns supply a JSON config. Use a separate long row for each endpoint with distinct qualifiers or errors. Do not use defaults for uncertain facts.

~~~json
{
  "columns": {"id": "code", "smiles": "structure"},
  "defaults": {"assay": "binding"},
  "condition_columns": ["buffer"],
  "measurements": [
    {"column": "target A", "endpoint": "Ki", "unit": "nM", "target": "A"},
    {"column": "target B", "endpoint": "Ki", "unit": "nM", "target": "B"}
  ],
  "selectivity": [{"on": {"target": "A"}, "off": {"target": "B"}, "basis": "Same protocol and comparable conditions confirmed"}],
  "objectives": [{"panel": {"target": "A"}, "goal": "lower"}, {"panel": {"target": "B"}, "goal": "higher"}]
}
~~~

Each selector must identify exactly one panel. Objectives use normalized measured values, including nM for p inputs. Use their own direction for each endpoint. Review missing and censored results before comparing coverage.

## Series and modes

- Use series for curated boundaries. Map each series to a connected core SMILES via cores, as in [the example](../assets/exploratory.json). Use unique terminal [*:1], [*:2] and so on. With one core, a blank series uses it. Without cores, grouping uses ring scaffolds within each supplied series and an optional single_cut fallback. Disable fallback with false.
- For bifunctional degraders supply warhead, linker and e3 fragment SMILES consistently per compound. Use [*:1] on the warhead and linker, [*:2] on linker and recruiter. Check exit vectors and attachment semantics. Reassembly is required. Component comparisons are whole swaps, with no inferred binding role. Keep DC50, Dmax and viability separate.
- Mode defaults to exploratory. In hypothesis mode use two string IDs in anchor, expected increase or decrease in pActivity or the linear score, and optionally min_delta in those score units. In retrospective mode give a sequence of unique string IDs. See the example configs. The optional --mode overrides the config mode. Do not mix mode-specific keys.
- similarity and cliff_log control cliff screening. No fixed cutoffs imply significance. Use curated series, typically tens to hundreds of compounds. Pair enumeration grows quadratically and gap tables can be large.
