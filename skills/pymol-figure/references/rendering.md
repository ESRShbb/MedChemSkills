# Reproducible rendering

## Environment

Use the installation's Python interpreter with `pymol2` and Pillow. First run `python scripts/render.py probe`. It starts PyMOL, saves a scene, reopens it independently and renders a transparent PNG. No version whitelist or private licensing API is used. If import fails, check the interpreter. If embedded startup is unavailable, use the installed application's normal script/GUI route and verify its output separately; the bundled renderer requires the embedded interface. For commercial installations check for evaluation marks and use the vendor's normal licensing procedure.

Run the commands below with that interpreter, replacing `python` as needed. Paths are relative to your current directory; the config's `input` is relative to the config file.

```sh
python scripts/render.py inspect path/to/model.cif
python scripts/render.py render path/to/config.json path/to/new-output
python scripts/compose.py path/to/new-output path/to/new-output/figure.svg --title "Protein鈥搇igand structure"
```

The renderer requires a new output directory. Failed runs retain `validation.json` and partial artifacts; choose another directory after correcting input. The config stored in output contains the exact overview camera and a relative copy of the input. Rebuild with the same script and that config into another new directory. Software versions and rendering can affect visual reproducibility.

## Configuration

See `examples/1atp.json` for a real public example. Required fields: `input`, `provenance.source`, `provenance.type`, `protein`, `ligand`. Provenance type: `experimental`, `predicted`, `docking`, `md`, or `other`. The example selects one protein chain; it is not an assertion that every other component is biologically irrelevant.

Optional fields:

| Key | Meaning/default |
|---|---|
| `state` | Displayed state, 1; all states are preserved and checked |
| `style` | `cartoon`, `surface`, `surface-cartoon` (default) |
| `colors` | List of `{selection, rgb}` for protein subsets; RGB 0..1 |
| `ligand_carbon` | Carbon RGB; heteroatoms retain element colors |
| `surface_transparency` | 0 opaque to 1 transparent; default 0.9 |
| `stick_radius` | Radius in 脜; default 0.20 |
| `residues` | Explicit protein selection to show as sticks |
| `waters` | Explicit deposited solvent selection; oxygen shown as spheres |
| `distances` | List of `{a, b, kind, evidence}`; each endpoint must select exactly one atom |
| `size` | PNG pixel dimensions; default `[1800,1400]` |
| `view` | Exact 18-number PyMOL camera; takes priority over automatic framing |
| `rotate` | Camera turns, e.g. `[["y",30],["z",20]]`; used only without `view` |
| `site_buffer` | Local zoom buffer in 脜; default 7 |

Selections are PyMOL selection expressions scoped to the single loaded object `structure_obj`. Review altlocs and residue identities before using them. All atoms are retained even when hidden. Selected key residues include backbone sticks, intentionally avoiding a claim that glycine has a side chain. Chain naming in mmCIF can differ from publication notation: inspect first.

No contacts are generated automatically. Explicit distances are recorded in 脜 at the chosen state; `kind` and `evidence` are supplied descriptions, not chemically validated classifications. Inspect that each shown distance has visible endpoints.

## Appearance and downstream layout

Transparent PNGs carry 300 dpi metadata, but pixel dimensions and final placed size determine resolution. Avoid stretching. SVG annotations are editable; SVG embeds raster protein panels. Compose can place a callout without color thresholds, but cannot choose a scientifically useful camera or guarantee an attractive leader route.

For optional conceptual soft lighting, first improve PyMOL light balance. A white outer glow on white contributes little. Any alpha-derived rim or shadow should remain a separate, optional layer and must not alter the protein contour or obscure binding-site evidence. Do not use generated artwork as atom-coordinate evidence.

Public example: download `https://files.rcsb.org/download/1ATP.cif` next to `examples/1atp.json`, then run `python scripts/render.py render examples/1atp.json demo-output` from this skill folder. The example is optional; CI does not download coordinates.
