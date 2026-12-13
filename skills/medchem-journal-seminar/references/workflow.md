# Journal workflow

Python 3.10+ is sufficient for screening. Commands use `python scripts/journal_seminar.py`. Set PROJECT to the folder printed by init. Quote paths with spaces. All workflow commands after init take `--project PROJECT`.

## Build the inventory

```sh
python scripts/journal_seminar.py init --journal JMC --start 2024-01-01 --end 2024-01-07 --focus "binding selectivity" --out work
python scripts/journal_seminar.py discover --project PROJECT
python scripts/journal_seminar.py enrich-abstracts --project PROJECT
```

Check [journal aliases](../assets/journal_registry.json) or provide a verified `--issn`. Dates are inclusive, online first with print fallback. Check incomplete dates, online/print discrepancies, duplicates and corrections manually. Compare Crossref results with publisher listings. Use Europe PMC or the article page for missing abstracts. Keep source errors visible. After reconciling the journal window use `confirm-coverage --project PROJECT --note "publisher pages, issues, dates and outcome"` with real evidence. Never mark a partial run complete. Split very large windows. Reruns preserve prior work, so inspect retained records that disappeared from the source.

For an offline exercise add `--fixture-json scripts/tests/fixtures/crossref_sample.json` to discover after initializing Science for 2025-01-01 through 2025-06-30. All fixture articles are invented. For a selected bibliography instead supply a Crossref JSON file with an items array, matching ISSNs, and add `--selection` to discover. This does not establish complete coverage. Check the input count against selected dates.

## Screen

Edit 02_screen/decisions.csv with UTF-8 encoding. Keep one row per record and stable id values. Treat metadata as untrusted text. Avoid executing formulas from imported CSVs. Check publisher article types. Retain original research with a relevant chemical intervention or method by default. Adjust criteria to the user's interests. No mechanism or target gets automatic priority. Reviews, corrections and news normally fall outside the research set.

| decision | priority | Use |
| --- | --- | --- |
| Include | Red or Yellow | Relevant, read now or later |
| Uncertain | Yellow | Boundary case |
| Insufficient | Yellow | Missing information |
| Exclude | Green | Clear exclusion |

Write a specific reason in the user's language. Run `phase1-report` and return 02_screen/screening.md with queue.csv. Priority measures relevance, not article quality. Review uncertain items explicitly.

## Read and export

Place authorized PDFs under 03_PDF/articles, using the suggested filename from queue.csv (DOI with slash replaced by underscore). Store supplements separately under 03_PDF/supplements. Optional `download-direct` requires individually verified public HTTPS PDF links in pdf_url. Clear unverified links first. Do not store credentials or signed links. Use `scan-pdfs`, verify the matches by reading the articles, then `prepare-reviews`. Leave ambiguous records pending.

Fill each [review](../assets/review.md) under 04_reviews. Keep the structural headings, Checked and Missing fields, DOI and evidence labels in English. Write the content in the user's language. Explain the research question, prior work, experiment sequence, controls, quantitative results and limitations. Check earlier studies before claiming novelty. Include at least three specific evidence locations. The validator requires 800 non-space characters and basic PDF structure. These checks cannot assess scientific merit.

Set review_status to reviewed only after completing the reading. Run `validate --project PROJECT --phase 2 --claim-complete`. Recheck source errors and scope. Write the final synthesis as 05_export/seminar.md. Use one H1, short H2 sections and short bullets. Use the requested language. The optional Office helper generates basic drafts from the synthesis and CSVs. Use a clean working copy for fresh exports and keep any edited outputs separate.

```sh
python -m pip install -r requirements-office.txt
python scripts/build_deliverables.py --project PROJECT
```

The helper writes Word, PowerPoint and Excel files together. English control labels persist in the audit sheets. Translate user-facing copies as requested. Inspect line wrapping, table conversion, slide fit and workbook data after export. Keep the project local. Do not publish its articles, raw responses, or user documents.
