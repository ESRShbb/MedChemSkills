---
name: pymol-figure
description: Create reproducible protein–ligand figures with PyMOL from PDB/mmCIF coordinates, or make scoped visual edits to existing PSE sessions. Use for cartoons, transparent surfaces, binding-site views, residue sticks and editable figure annotations. Supports literature-specified contacts and geometry-based candidate profiling; does not dock or predict structures.
---

# PyMOL Figure

Make a scientific figure whose structure, provenance and editable scene remain recoverable. Match the user's reference and destination size; the included colors and camera are starting points, not a mandatory style.

## Choose a route

- **New coordinate-based figure:** read [rendering.md](references/rendering.md). First run `python scripts/render.py probe` with the target interpreter. Record the actual version and probe result; do not reject installations by version number. Use `scripts/render.py` for PDB/mmCIF inputs. It supports surface/cartoon/sticks, explicit atom-pair distances, two scenes and independent ligand masks.
- **Existing PSE, minimal change:** read [existing-session.md](references/existing-session.md). Do not pass a PSE through the new-figure renderer or rebuild a scene merely to hide atoms.
- **Overall and local composite:** after rendering, use `scripts/compose.py` to create SVG with editable text, ellipse and leader. Structure images remain raster; 3D editing belongs in PSE and the rebuild configuration. Illustrator is optional.

- **Ligand–protein interaction figure:** for labeled binding residues, measured contacts or candidate detection, read [contacts.md](references/contacts.md). Distinguish specified interactions from tool candidates. Use dictionary chemistry, audit exact atom identities and keep an editable scene and a complete table. For a ternary complex report the two receptor chains separately.

## Establish scientific identity before styling

Inspect chains, residues, ligand identity, alternate locations, states, model source and displayed range. `render.py inspect INPUT` lists coordinates' inventory; it does not identify the biologically correct assembly or establish ligand chemistry. For a biological assembly, obtain/verify that assembly before rendering. Distinguish asymmetric unit from assembly, domain from full-length protein, and experimental coordinates from predictions or docking poses.

Select the intended ligand explicitly using object/chain/residue identity, not `organic` alone. Preserve coordinates, bonds, atom identities and state contents. A visual task does not authorize hydrogen addition/removal, optimization or redocking. Hide representations instead of deleting atoms. Never add DNA, a partner or a contact because a reference illustration contains one.

A distance line is a measurement, not proof of a hydrogen bond. Use explicit endpoints with a source and interaction description. Keep water bridges distinct from direct contacts and hydrophobic contacts. Preserve relevant deposited waters; do not invent waters. Functional regions, contact residues and mutation-sensitive sites can overlap without being equivalent.

## Design and inspect

Use surface for conceptual shape, cartoon for fold, and a few sticks for molecular detail. A transparent surface (~0.85–0.92 transparency) over an opaque cartoon is a useful optional style. Chain colors, residue colors and ligand element colors have separate purposes. Explain nonstandard residue colors in the caption.

Try camera rotation before increasing transparency. For elongated proteins or terminal ligands, compare a few oblique views. Change the camera, not relative molecular coordinates. An overview locates the site; a local view carries contacts and labels. Check actual final-size visibility rather than relying on a large image.

Use an independently rendered ligand alpha mask for callout placement. Do not infer positions from a particular RGB color. The mask shows projected ligand extent, including occluded parts; check the visible ligand in the actual overview. View both images and the composite. Adjust the camera or manual SVG annotation if a leader crosses the protein or the site remains hidden.

## Verify and deliver

Keep source hashes and input provenance. Compare atom identity, bond connectivity and coordinates in every state before and after styling and in a fresh PSE instance. The included renderer records these checks and fails on false results. This establishes preservation of the PyMOL-loaded model, not independent verification of PDB chemistry or biological claims.

Review full figure, dense region at high zoom and intended-size preview. Inspect transparent images on white and dark backgrounds for halos, clipping and missing alpha. Rendered image equality is version-sensitive; structural equality does not guarantee appearance equality.

Deliver PSE, PNG, configuration and source reference; include source coordinates only when redistribution is allowed. The helper copies its input into the output for rebuilding: remove that copy from any public package containing private inputs. SVG is optional. Do not claim the image is fully vector, or that a PML loading a PSE independently rebuilds it. Report technical checks separately from visual review and scientific limitations.
