# Scoped edits to an existing PSE

Work on a copy. Snapshot every molecular object/state, bond graph, atom identity, enabled objects, camera, scenes, labels and measurement objects before editing. Preserve the native scene unless a requested change requires otherwise. The new-figure helper intentionally refuses PSE inputs.

## Hiding protein hydrogens

Use scoped `hide` operations on `polymer.protein and sidechain and hydro` for sticks, lines, spheres and nonbonded representations as applicable. Do not call `remove`, `h_add` or geometry optimization. Check the actual scene for alternate representations. Preserve ligand hydrogen display unless asked otherwise.

Inspect existing measurement endpoints after hiding. If a line becomes detached, map the endpoint to an unambiguous atom and its bonded heavy atom using the actual molecular bond graph. Do not match by nearest heavy atom alone. Reject ambiguous coordinates, alternate locations, unsupported multistate mappings and unknown donors. N, O and S donors require chemical review; do not generalize a single N–H case to every endpoint.

Changing H···acceptor to donor···acceptor changes the distance definition. Record both atom identities and distances, keep interaction type explicit, and update affected labels/captions. A long heavy-atom distance is not automatically a hydrogen bond. Keep disabled measurements disabled; do not discover or add contacts while merely revising presentation.

Prefer documented commands to recreate an explicitly verified atom-pair distance and restore its settings. PyMOL session arrays obtained from `get_session()` are internal/version-sensitive. Do not reuse numeric array offsets from an old session as a portable editor. If exact restoration cannot be established, leave that object unchanged and report it.

## Acceptance

Reopen the saved PSE in a new instance. Verify structure, camera, object enable states, scenes and the semantic identities/distances of measurement endpoints. Internal serialized arrays may differ after reload, so a raw inequality must be investigated rather than ignored or automatically interpreted as changed chemistry. Never print a success message unconditionally after a failed comparison.

Render before/after at the same size and camera. Labels may exist only in downstream Illustrator artwork, not in PSE; do not claim to preserve labels that were never in the session. Deliver the edited PSE, preview and a concise change record, including unresolved interactions.
