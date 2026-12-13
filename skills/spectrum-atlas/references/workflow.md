# Input, layout and verification

Run from this skill folder with Python 3.10+ and `python -m pip install -r requirements.txt`. Word or another compatible office renderer is needed only to produce a PDF. The helpers do not require Office automation.

## Reproduce a synthetic example

```sh
python scripts/demo.py demo
python scripts/build_atlas.py demo/input.json --plan
python scripts/build_atlas.py demo/input.json --out result
python scripts/qc_atlas.py result/atlas.docx --plan result/plan.json --expect-pages 2
```

Open the file and export it as result/atlas.pdf without changing page size. Run the following in a new preview directory.

```sh
python scripts/qc_atlas.py result/atlas.docx --plan result/plan.json --pdf result/atlas.pdf --sheets preview --expect-pages 2
```

Expect two pages, Demo A proton then carbon NMR, one spectrum per caption. The traces are simulated for layout only.

## Input

```json
[
  {"id":"Demo A","kind":"1H","image":"trace-1.png","sample":"Mock sample"},
  {"id":"Demo A","kind":"13C","image":"trace-2.png"}
]
```

Use a UTF-8 JSON array. Images must be single, upright PNG or JPEG files under the input directory. Optional sample and note fields are strings. Keep ID unique across batches or use distinct IDs. First appearance determines compound order. Within a compound the order is Record, 1H, 13C, 19F, IR, HRMS, HPLC. Record pages require archive mode. Repeated modalities retain source order. Notes appear in both presets. Missing modalities do not create blank pages.

For reordering custom layouts reuse the original JSON manifest. A prefixed label or sample in a DOCX may become part of the parsed ID. For DOCX input use simple captions such as `DemoA 1H NMR` followed by one inline picture, or a caption with an image in the same paragraph. The parser also recognizes Chinese notebook labels and supplementary record captions. Confirm any proposed prefix-based attachment. Complex tables, free text, sample labels embedded in IDs and ambiguous captions require an explicit JSON mapping. DOCX import uses the embedded image bytes. Check for original rotations, annotations and display crops before use.

## Options

- `--ids DemoB DemoA` selects and orders IDs. Quote IDs containing spaces. `--start DemoB` begins a contiguous suffix.
- `--template layout.json` takes a JSON object such as `{"label":"S{page}. {id} {sample}","font":"Arial","size":11,"width_cm":14}`. ID is required. The modality is appended. The A4 layout accepts 8–18 pt and 1–14.7 cm. Tall images shrink proportionally. Check font availability and long labels in the renderer.
- `--trim` considers white margins only for records and HRMS. Run `python scripts/cutline_sheets.py --docx result/atlas.docx --plan result/plan.json --out crops --all` for top-edge previews. Check all four edges against originals. Rebuild without trimming on any uncertainty.

## Interpreting QC

QC writes atlas.qc.json. Check passed, failures, duplicates, placeholder_pages, crop_edges and render. Some diagnostics use Chinese. Compare file hashes and captions to the plan, source_index to the original manifest row (one-based) or DOCX paragraph (zero-based). A repeated source image may be intentional. Review even when inherited duplicates pass. Check source resolution at display size (300 dpi) and after trimming (250 dpi). Use a fresh PDF from this build. Geometry checks alone cannot identify a stale PDF or verify peak assignments.
