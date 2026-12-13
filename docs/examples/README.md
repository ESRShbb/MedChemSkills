# Journal seminar and spectrum atlas

## Compare a paper’s text with its binding table

Read the [annotated review](journal-review.md) and [seminar outline](seminar.md). The table and the narrative use different levels of rounding. The notes keep both sets of numbers visible. Only one paper was selected for the full-text exercise.

To repeat the selection, work in the [journal skill](../../skills/medchem-journal-seminar/SKILL.md) folder. Save the [Crossref record](https://api.crossref.org/works/10.1021/acs.jmedchem.5b01135) as work.json. The commands use the online publication date.

```sh
python -c "import json, pathlib; p=pathlib.Path; item=json.loads(p('work.json').read_bytes())['message']; p('selected.json').write_text(json.dumps({'items':[item]}),encoding='utf-8')"
python scripts/journal_seminar.py init --journal JMC --start 2015-09-14 --end 2015-09-14 --focus "Binding selectivity" --out work
python scripts/journal_seminar.py discover --project work/Journal_of_Medicinal_Chemistry_2015-09-14_2015-09-14 --fixture-json selected.json --selection
```

1. Follow the [screening instructions](../../skills/medchem-journal-seminar/references/workflow.md). This example uses Include, Red and a reason about direct comparisons of binding between BET domains. Run phase1-report.
2. Obtain the [open article and supplements](https://pmc.ncbi.nlm.nih.gov/articles/PMC4770307/). Place the main PDF in 03_PDF/articles as `10.1021_acs.jmedchem.5b01135.pdf`. Run scan-pdfs and prepare-reviews. Verify the match.
3. Compare the review with the paper. Use the checked [review text](journal-review.md) in the generated report file and set review_status to reviewed only after inspection. Put the [outline](seminar.md) in 05_export/seminar.md. Run phase 2 validation and the optional export command in the workflow.
4. Inspect the Word summary, slides and workbook. The workbook retains the selected DOI and your reading decision. For a whole journal window run discovery without the selection or fixture flags and cross-check coverage.

## Build a two-page atlas

![Top portions of the two Word pages rendered from simulated traces](atlas.png)

These are layout demonstrations. The peaks have no chemical assignment. From the [spectrum skill](../../skills/spectrum-atlas/SKILL.md) folder, follow the [reproduction commands](../../skills/spectrum-atlas/references/workflow.md). The generator writes two original PNGs and a JSON manifest. Check for two DOCX pages, proton before carbon, two matching image hashes and two distinct captions. Export to PDF for pagination checks. The preview shows the upper portion of each page.
