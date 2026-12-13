"""Structure-only grouping, reversible fragmentation and matched comparisons."""

from collections import defaultdict
from itertools import combinations
import json
from rdkit import Chem
from rdkit.Chem import rdRGroupDecomposition as rg, rdFingerprintGenerator
from rdkit.Chem.Scaffolds import MurckoScaffold
from rdkit import DataStructs
from records import canonical


def as_fragment(m):
    return Chem.MolToSmiles(m, canonical=True, isomericSmiles=True)


def fragment_size(s):
    params = Chem.SmilesParserParams()
    params.removeHs = False
    return Chem.MolFromSmiles(s, params).GetNumHeavyAtoms()


def configure_cores(config):
    cores = {}
    for name, s in config.get("cores", {}).items():
        m = Chem.MolFromSmiles(s)
        if m is None or len(Chem.GetMolFrags(m)) != 1:
            raise ValueError(f"Check core SMILES for {name}")
        labels = []
        for atom in m.GetAtoms():
            if atom.GetAtomicNum() == 0:
                if not atom.GetAtomMapNum() or atom.GetDegree() != 1:
                    raise ValueError("Use numbered terminal [*:n] core attachments")
                labels.append(atom.GetAtomMapNum())
            elif atom.GetAtomMapNum():
                raise ValueError("Only attachment points can be mapped")
        if len(set(labels)) != len(labels):
            raise ValueError("Duplicate attachment label")
        cores[name] = m
    return cores


def protac(r, m):
    parts = {}
    for key, expected in (("warhead", [1]), ("linker", [1, 2]), ("e3", [2])):
        frag = Chem.MolFromSmiles(r[key])
        if frag is None or len(Chem.GetMolFrags(frag)) != 1:
            raise ValueError("invalid fragment")
        labels = sorted(a.GetAtomMapNum() for a in frag.GetAtoms() if not a.GetAtomicNum())
        if (
            any(a.GetDegree() != 1 for a in frag.GetAtoms() if not a.GetAtomicNum())
            or labels != expected
            or any(a.GetAtomicNum() and a.GetAtomMapNum() for a in frag.GetAtoms())
        ):
            raise ValueError("wrong terminal labels")
        parts[key] = as_fragment(frag)
    joined = Chem.molzip(Chem.MolFromSmiles(".".join(parts.values())))
    Chem.SanitizeMol(joined)
    if canonical(joined) != canonical(m):
        raise ValueError("PROTAC reassembly mismatch")
    return parts


def structure_map(mols, info, rows, config):
    cores = configure_cores(config)
    annotations = defaultdict(set)
    for r in rows:
        annotations[r["id"]].add(tuple(r[k] for k in ("series", "warhead", "linker", "e3")))
    groups = defaultdict(list)
    assign = {}
    high = {}
    notes = {}
    for k, m in sorted(mols.items()):
        if len(annotations[k]) != 1:
            notes[k] = "conflicting series or fragment assignments"
            continue
        name, w, l, e = next(iter(annotations[k]))
        if any((w, l, e)):
            try:
                parts = protac(dict(warhead=w, linker=l, e3=e), m)
            except Exception:
                notes[k] = "check PROTAC identity and two attachment labels"
                continue
            tag = "PROTAC / " + (name or "unassigned")
            assign[k] = (tag, "verified components", parts)
            info[k].update(series=tag, **parts, linker_heavy_atoms=fragment_size(parts["linker"]))
            continue
        if cores:
            if not name and len(cores) == 1:
                name = next(iter(cores))
            if name not in cores:
                notes[k] = "specify a matching core name"
                continue
        else:
            core = MurckoScaffold.GetScaffoldForMol(m)
            if not core.GetNumAtoms():
                notes[k] = "acyclic: supply a core or inspect single-cut pairs"
                continue
            scaffold = canonical(core)
            name = (name + " / " if name else "") + scaffold
            cores_key = ("auto", name)
            groups[cores_key].append((k, scaffold))
            continue
        groups[("specified", name)].append((k, ""))
    for (mode, name), members in groups.items():
        ids = [k for k, _ in members]
        core = cores[name] if mode == "specified" else Chem.MolFromSmiles(members[0][1])
        opts = rg.RGroupDecompositionParameters()
        opts.includeTargetMolInResults = True
        opts.substructMatchParams.useChirality = True
        opts.onlyMatchAtRGroups = any(not a.GetAtomicNum() for a in core.GetAtoms())
        opts.timeout = 30
        if len(ids) == 1 and not opts.onlyMatchAtRGroups:
            notes[ids[0]] = "singleton scaffold"
            info[ids[0]]["series"] = name
            continue
        try:
            data, miss = rg.RGroupDecompose([core], [mols[k] for k in ids], asRows=True, options=opts)
        except Exception:
            notes.update({k: "decomposition failed or timed out" for k in ids})
            continue
        for i in miss:
            notes[ids[i]] = "unmatched core"
        matched = [k for i, k in enumerate(ids) if i not in miss]
        if len(data) != len(matched):
            raise ValueError("decomposition length mismatch")
        for k, row in zip(matched, data):
            target = row.pop("Mol")
            try:
                rebuilt = Chem.molzip(row)
                Chem.SanitizeMol(rebuilt)
                if canonical(rebuilt) != canonical(mols[k]) or canonical(target) != canonical(mols[k]):
                    raise ValueError
            except Exception:
                notes[k] = "round-trip failed"
                continue
            c = as_fragment(row.pop("Core"))
            parts = {n: as_fragment(v) for n, v in sorted(row.items())}
            if any(sum(not a.GetAtomicNum() for a in f.GetAtoms()) != 1 for f in row.values()):
                notes[k] = "bridged or multi-attachment fragment: inspect manually"
                continue
            if not parts:
                notes[k] = "no variable sites"
                continue
            idx = {n: json.loads(v.GetProp("_rgroupTargetAtoms")) for n, v in row.items()}
            # Indices refer to the returned target which can carry explicit H atoms.
            high[k] = (target, idx)
            assign[k] = (name, c, parts)
            info[k].update(series=name, core=c, **parts)
            # Plain dummy atoms in SMILES are not wildcard queries. Use SMARTS for positional checks.
            query = Chem.MolFromSmarts(c)
            matches = (
                Chem.AddHs(mols[k]).GetSubstructMatches(
                    query, useChirality=True, uniquify=False, maxMatches=2
                )
                if query
                else []
            )
            if len(matches) != 1:
                info[k]["alignment"] = "check symmetric or alternative embeddings"
    for k, reason in notes.items():
        info[k]["mapping_note"] = reason
    return assign, high


def single_cuts(m):
    # Two oriented products from one non-ring single bond. Keep the larger side as context.
    for bond in m.GetBonds():
        if bond.IsInRing() or bond.GetBondType() != Chem.BondType.SINGLE:
            continue
        broken = Chem.FragmentOnBonds(m, [bond.GetIdx()], dummyLabels=[(0, 0)])
        for atom in broken.GetAtoms():
            if not atom.GetAtomicNum():
                atom.SetAtomMapNum(1)
        indices = []
        parts = Chem.GetMolFrags(broken, asMols=True, fragsMolAtomMapping=indices)
        if len(parts) != 2:
            continue
        for i in (0, 1):
            if parts[i].GetNumHeavyAtoms() < max(3, 2 * parts[1 - i].GetNumHeavyAtoms()):
                continue
            context, sub = map(as_fragment, (parts[i], parts[1 - i]))
            check = Chem.molzip(Chem.MolFromSmiles(context + "." + sub))
            Chem.SanitizeMol(check)
            if canonical(check) != canonical(m):
                continue
            yield context, sub, [a for a in indices[1 - i] if a < m.GetNumAtoms()]


def relationships(mols, assigned, info, config):
    series = defaultdict(list)
    pairs = {}
    multi = {}
    for k, (name, c, parts) in assigned.items():
        series[name, c, tuple(sorted(parts))].append(k)
    for (name, c, _), members in series.items():
        for a, b in combinations(sorted(members), 2):
            left, right = assigned[a][2], assigned[b][2]
            diff = [n for n in left if left[n] != right[n]]
            if len(diff) != 1:
                multi[a, b] = diff
                continue
            n = diff[0]
            pairs[a, b] = dict(
                a=a,
                b=b,
                series=name,
                site=n,
                context=c,
                before=left[n],
                after=right[n],
                method="component" if n in ("linker", "warhead", "e3") else "R-group",
            )
    # Supplement unassigned acyclic or singleton scaffolds. Never override a rejected core or a multi-site change.
    if not config.get("cores") and config.get("single_cut", True):
        index = defaultdict(list)
        for k, m in sorted(mols.items()):
            if info[k].get("mapping_note", "") not in (
                "",
                "singleton scaffold",
                "acyclic: supply a core or inspect single-cut pairs",
            ):
                continue
            if k in assigned and assigned[k][1] == "verified components":
                continue
            for ctx, sub, atoms in single_cuts(m):
                index[ctx].append((k, sub, atoms))
        for ctx, entries in sorted(index.items(), key=lambda t: -len(t[0])):
            for (a, x, ia), (b, y, ib) in combinations(entries, 2):
                if a == b or x == y or (a, b) in pairs or (a, b) in multi:
                    continue
                if info[a].get("input_series") != info[b].get("input_series"):
                    continue
                pairs[a, b] = dict(
                    a=a,
                    b=b,
                    site="single cut",
                    method="single cut",
                    context=ctx,
                    series=info[a].get("input_series") or "common context",
                    before=x,
                    after=y,
                    atoms_a=ia,
                    atoms_b=ib,
                )
    fp = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048, includeChirality=True)
    fps = {k: fp.GetFingerprint(m) for k, m in mols.items()}
    for (a, b), r in pairs.items():
        r["similarity"] = DataStructs.TanimotoSimilarity(fps[a], fps[b])
        r["review"] = "; ".join(
            sorted(
                {
                    note
                    for k in (a, b)
                    for note in [
                        info[k].get("alignment"),
                        "unspecified stereochemistry" if info[k]["unspecified_stereo"] else "",
                    ]
                    if note
                }
            )
        )
    return pairs, multi, fps
