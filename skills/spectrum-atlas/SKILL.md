---
name: spectrum-atlas
description: Assemble reviewed NMR, IR, HRMS, HPLC and record images into an editable one-image-per-page Word atlas for supporting information or archiving. Reorder a captioned DOCX and audit captions, images, crops and rendered pages. Use separate analysis tools for interpreting spectra.
---

# Spectrum atlas

Start with the user's verified compound order and image assignments. Keep originals read-only. Work in a new directory for every build. See [input, layout and checks](references/workflow.md) for schemas and options.

1. Prepare an ordered JSON list of PNG/JPEG references or inspect a captioned DOCX. Run `python scripts/build_atlas.py INPUT --plan` first. Resolve ambiguous pairings, skipped pages, repeat IDs and unexpected omissions against the source. Keep records out of public supporting information unless explicitly requested.
2. Choose `--preset si` (ID and modality) or `--preset archive` (adds sample if supplied). Use `--ids` for a specific sequence and `--template` for custom labels, width and type. Inspect the plan before building. Check each caption against the source spectrum, especially any compound with multiple batches.
3. Build with `--out NEW_DIRECTORY`. Keep atlas.docx and plan.json together. Check both with qc_atlas.py. For final pagination export the DOCX to a fresh PDF with a local office application and repeat QC with the PDF and thumbnail directory. Report rendering as pending if absent.
4. Inspect rendered pages and all crop, duplicate, low-resolution and placeholder flags. Return the editable file, plan, QC result and requested previews. Report structural checks separately from visual review and chemical identity.

Trimming is optional. It changes the Word display rectangle only. The complete source image, including cropped content and metadata, stays embedded. Never rely on cropping or the SI preset for redaction. Use reviewed, sanitized source copies for any public document.
