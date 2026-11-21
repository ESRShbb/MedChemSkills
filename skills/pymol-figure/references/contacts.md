# Ligand-first contact figures

Use this route when the question is **which ligand atoms contact which residues?** For a pocket overview only, use the coordinate renderer. Run scripts from the skill directory. All output directories must be new. The first release of this route supports a single-model, author-numbered **PDB**. The overview route also supports mmCIF. Never transfer serial numbers between coordinate files without remapping and checking identity.

## 1. Choose the ligand, chains and evidence route

Keep the original PDB unchanged. Identify the exact ligand by `resn:chain:resi`; verify the selected chain(s), atom names, insertion codes, alternate conformers and state. Use one chemically defined noncovalent ligand, not a mixture, metal site, covalent adduct or unresolved ligand conformer. Protein endpoints currently use standard ATOM records. `source_sha256` in each figure config binds serials to immutable input bytes. If the download changes, verify atom names, serials and coordinates before updating the hash.

**Specified contacts:** use a config like `examples/contacts/1m17-literature.json`. Each contact has an ID, type, ligand/protein atom serial lists, an optional water oxygen list, origin (`literature` or `user-specified`) and a traceable evidence note. A user request is not literature evidence. Use the original atom names, not drug ring positions or canonical protein numbering. Render with a Python environment containing PyMOL and Pillow:

```sh
python scripts/contact_scene.py 1M17.pdb examples/contacts/1m17-literature.json output-literature
```

**Candidate profiling:** use a separate environment with `prolif`, `rdkit` and `gemmi`. Download the exact deposited PDB and RCSB CCD component CIF. The profiler joins heavy atoms by name, obtains bonds and charges from the dictionary, uses only the experimental coordinates, and checks the full InChIKey (including stereo). It builds a receptor from selected chain ATOM records with RDKit. If receptor altlocs exist, choose one explicitly; ligand altlocs and contacts requiring ambiguous atoms do not pass. Record any selections in the figure caption. This is not pH-specific protonation modeling.

```sh
python scripts/contact_profile.py 1M17.pdb AQ4.cif AQ4:A:999 A table --altloc A
python scripts/contact_scene.py 1M17.pdb examples/contacts/1m17-candidate.json output-candidates --table table/candidates.json
```

Use `STI:A:201 A` for 1IEP or `759:D:301 A,D` for 5T35 with the corresponding dictionary. The ProLIF route retains every reported atom/group match, including repeated residue pairs. It uses implicit donor/acceptor geometry, hydrophobic, face-to-face/edge-to-face aromatic and cation–pi rules. It does not profile water bridges. A count is **not** a count of independent bonds or an affinity score. Absence is not evidence that an interaction does not exist. Separate the two protein chains in ternary-complex analysis; do not count protein–protein contacts as ligand hits.

**Optional PLIP import**, including water bridges where reported: run `plip -f input.pdb -x --nofix -o plip-output` in a separate working directory. Import the resulting XML against the original PDB using `python scripts/contact_candidates.py input.pdb report.xml RESN:CHAIN:NUMBER A result --expected-inchikey FULL_CCD_KEY`. The importer requires an exact ligand identity, partner residue, matching source atom/group coordinates, and deposited water O for water bridges. Unsupported/unmapped records stay in the table. An unverified or differing full InChIKey blocks rendering of the entire candidate table. Do not substitute the tool's own key as the reference. Never use a protonated analysis output in place of the original structure. A matching key alone does not validate geometric assignments.

## 2. Select and draw

Preserve `candidates.json` and `candidates.tsv` as the complete record. Explicit `show` IDs choose a display subset; use `[]` to draw none or omit `show` to select at most four diverse candidates (not confidence ranked). Candidate IDs are local to a given profile run; recheck the atoms before reusing them after tool/version changes. Keep specified and candidate panels separate. The presented examples use pinned source hashes and precomputed candidate tables.

Ligand carbon is orange; protein residues use thinner sticks. In two-chain figures the first listed chain has pale-green carbons, the second light blue by default; `chain_colors` can override both (the 5T35 example keeps VHL green and BRD4 blue). Residue labels are generated from deposited identities, connected to their residue with thin gray leaders, and editable in the PSE. `label_offsets` may map a residue such as `MET:A:769` to `[dx,dy]` in screen-plane angstroms. Set `distance_labels` true only for legible measurements. H-bond dashes (teal) connect heavy atoms, water bridges (blue) have two legs and an explicit water oxygen, aromatic/cation–pi lines (purple) connect appropriate atom/group centers, and hydrophobic contacts display the residues without lines. Treat group-center distances as such, not atomic distances. The geometry record retains detector-specific angles and rules. The structure is unchanged by label and centroid helper objects.

## 3. Review and deliver

Inspect the full-size PNG and a publication-size preview. Check labels, terminal atoms, line type, water identities, orientation and chains. Compare **atom pairs and roles**, not just residue names, when checking a known interaction. Deliver the PSE, PNG, config, source hashes, `displayed.json`, caption, and complete candidate table. The fresh-session check covers original coordinates/bonds/states, labels and scene/object presence; it does not establish chemistry or binding mechanism.
