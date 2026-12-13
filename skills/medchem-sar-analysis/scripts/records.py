"""Read local records and keep identity, conditions and measurement provenance separate."""

import csv
import math
import re
import statistics
from collections import defaultdict

from rdkit import Chem
from rdkit.Chem import Descriptors, Crippen, rdMolDescriptors

FACTORS = {"m": 1e9, "mm": 1e6, "um": 1e3, "nm": 1.0, "pm": 1e-3}
TITERS = {"ic50", "ec50", "ki", "kd", "dc50", "cc50", "gi50", "ac50"}
PERCENT = {"inhibition", "degradation", "dmax", "activity", "viability", "remaining", "response"}
CONTEXT = (
    "assay",
    "target",
    "species",
    "cell",
    "time",
    "dose",
    "temperature",
    "batch",
    "plate",
    "protocol",
    "sample_type",
    "conditions",
    "ph",
    "substrate",
    "cofactor",
    "matrix",
    "readout",
    "study",
)
FIELDS = (
    "id",
    "smiles",
    "endpoint",
    "value",
    "unit",
    "relation",
    *CONTEXT,
    "replicate",
    "replicate_type",
    "qc",
    "series",
    "source",
    "order",
    "warhead",
    "linker",
    "e3",
    "structure_index",
    "direction",
    "error",
)
ALIASES = {
    "compound_id": "id",
    "compound": "id",
    "name": "id",
    "canonical_smiles": "smiles",
    "isomeric_smiles": "smiles",
    "units": "unit",
    "qualifier": "relation",
    "cell_line": "cell",
    "concentration": "dose",
    "assay_id": "assay",
    "assay_type": "protocol",
    "timepoint": "time",
    "time_point": "time",
    "batch_id": "batch",
    "化合物编号": "id",
    "活性": "value",
    "单位": "unit",
    "靶点": "target",
    "编号": "id",
}


def norm(s):
    return str(s).strip().lower().replace("µ", "u").replace("μ", "u").replace("₅₀", "50")


def header(s):
    h = re.sub(r"[\s()\[\]/_-]+", "_", norm(s)).strip("_")
    return ALIASES.get(h, h)


def canonical(mol):
    mol = Chem.Mol(mol)
    for a in mol.GetAtoms():
        a.SetAtomMapNum(0)
    return Chem.MolToSmiles(Chem.RemoveHs(mol), isomericSmiles=True)


def external(path):
    ext = path.suffix.lower()
    if ext == ".sdf":
        with path.open("rb") as handle:
            ms = list(Chem.ForwardSDMolSupplier(handle))
    elif ext == ".cdxml":
        ms = list(Chem.MolsFromCDXMLFile(str(path)))
    else:
        raise ValueError("Expected SDF or CDXML")
    for i, m in enumerate(ms, 1):
        if m is None:
            raise ValueError(f"Unreadable structure record {i}. Check the original export.")
        props = {header(k): m.GetProp(k) for k in m.GetPropNames()}
        if not props.get("id") and m.HasProp("_Name"):
            props["id"] = m.GetProp("_Name").strip()
        props["smiles"] = canonical(m)
        props["structure_index"] = str(i)
        yield i, props


def tabular(path, sheet=None):
    if path.suffix.lower() == ".sdf":
        yield from external(path)
        return
    if path.suffix.lower() == ".xlsx":
        import openpyxl

        book = openpyxl.load_workbook(path, read_only=True, data_only=False)
        try:
            if len(book.worksheets) > 1 and not sheet:
                raise ValueError("Choose --sheet for a multi-sheet workbook")
            ws = book[sheet] if sheet else book.worksheets[0]
            rows = []
            for line in ws:
                if any(c.data_type in {"f", "e"} for c in line):
                    raise ValueError("Use an audited values-only sheet without formulas or errors")
                rows.append([c.value if c.value is not None else "" for c in line])
        finally:
            book.close()
    elif path.suffix.lower() in {".csv", ".tsv", ".smi", ".smiles"}:
        with path.open(encoding="utf-8-sig", newline="") as f:
            if path.suffix.lower() in {".smi", ".smiles"}:
                for i, line in enumerate(f, 1):
                    if not line.strip():
                        continue
                    sm, id_ = line.strip().split(maxsplit=1)
                    yield i, {"id": id_, "smiles": sm}
                return
            rows = list(csv.reader(f, delimiter="\t" if path.suffix.lower() == ".tsv" else ","))
    else:
        raise ValueError("Use CSV, TSV, XLSX, SDF or SMILES with IDs")
    if not rows:
        raise ValueError("Empty table")
    names = [header(v) for v in rows[0]]
    if len(set(names)) != len(names) or "" in names:
        raise ValueError("Missing or duplicate header after normalization")
    for i, row in enumerate(rows[1:], 2):
        if not any(str(v).strip() for v in row):
            continue
        if len(row) != len(names):
            raise ValueError(f"Column count at row {i}")
        yield i, {k: str(v).strip() for k, v in zip(names, row)}


def read_input(path, config, structures=None, sheet=None):
    lookup = {}
    if structures:
        for i, r in external(structures):
            key = r["structure_index"] if structures.suffix.lower() == ".cdxml" else r.get("id")
            if not key or key in lookup:
                raise ValueError(f"Missing or duplicated structure key at record {i}")
            lookup[key] = (r["smiles"], i)
    results = []
    for i, record in tabular(path, sheet):
        r = dict(record)
        for key, col in config.get("columns", {}).items():
            if key not in FIELDS or header(col) not in record:
                raise ValueError(f"Check mapping for {key}")
            r[key] = record[header(col)]
        for k, v in config.get("defaults", {}).items():
            if k not in FIELDS:
                raise ValueError(f"Unknown default {k}")
            if not r.get(k):
                r[k] = str(v)
        base = {k: r.get(k, "") for k in FIELDS}
        base["row"] = i
        extras = config.get("condition_columns", [])
        if extras:
            if any(header(k) not in r for k in extras):
                raise ValueError("Missing custom condition column")
            import json

            base["conditions"] = json.dumps(
                [base["conditions"]] + [r[header(k)] for k in extras], ensure_ascii=False
            )
        if not base["id"]:
            raise ValueError(f"Missing id at row {i}")
        if structures:
            key = base["structure_index"] if structures.suffix.lower() == ".cdxml" else base["id"]
            if key not in lookup:
                raise ValueError(f"Missing structure mapping at row {i}")
            sm, idx = lookup[key]
            if base["smiles"] and (
                Chem.MolFromSmiles(base["smiles"]) is None
                or canonical(Chem.MolFromSmiles(base["smiles"])) != sm
            ):
                raise ValueError(f"Conflicting structure sources at row {i}")
            base.update(smiles=sm, structure_index=str(idx))
        assays = list(config.get("measurements", []))
        if not assays and "value" not in r:
            for name in r:
                match = re.fullmatch(r"(ic50|ec50|kd|ki|dc50|cc50|gi50|ac50)_(pm|nm|um|mm|m)", name)
                if match:
                    ep, unit = match.groups()
                    assays.append(dict(column=name, endpoint=ep, unit=unit))
                elif name in TITERS and base["unit"]:
                    assays.append(dict(column=name, endpoint=name))
        if not assays:
            if "value" not in r and any(k in TITERS for k in r):
                raise ValueError("Provide units or explicit measurement mappings")
            results.append(dict(base, column="value"))
        for meta in assays:
            spec = dict(meta)
            name = header(spec.pop("column"))
            if name not in r or set(spec) - set(CONTEXT) - {"unit", "endpoint", "direction"}:
                raise ValueError(f"Check measurement mapping for {name}")
            results.append(
                {**base, **{k: str(v) for k, v in spec.items()}, "column": name, "value": r[name]}
            )
    if not results:
        raise ValueError("No input records")
    return results


def identity(rows, flags):
    mols = {}
    by_id = defaultdict(set)
    by_sm = defaultdict(set)
    info = {}
    for r in rows:
        id_ = r["id"]
        s = r["smiles"]
        if not s or any(ch.isspace() for ch in s):
            flags[id_].add("missing or non-plain SMILES")
            continue
        m = Chem.MolFromSmiles(s)
        if m is None or not m.GetNumHeavyAtoms() or any(not a.GetAtomicNum() for a in m.GetAtoms()):
            flags[id_].add("invalid or incomplete molecule")
            continue
        sm = canonical(m)
        by_id[id_].add(sm)
        by_sm[sm].add(id_)
        if len(Chem.GetMolFrags(m)) != 1:
            flags[id_].add("multiple components: check salt or mixture")
        if len(by_id[id_]) > 1:
            flags[id_].add("same ID with different structures")
        if id_ in mols:
            continue
        m = Chem.MolFromSmiles(sm)
        mols[id_] = m
        info[id_] = dict(
            id=id_,
            input_series=r["series"],
            smiles=sm,
            MW=round(Descriptors.MolWt(m), 3),
            cLogP=round(Crippen.MolLogP(m), 3),
            TPSA=round(rdMolDescriptors.CalcTPSA(m), 2),
            HBD=rdMolDescriptors.CalcNumHBD(m),
            HBA=rdMolDescriptors.CalcNumHBA(m),
            rotatable=rdMolDescriptors.CalcNumRotatableBonds(m),
            unspecified_stereo=sum(
                x.specified == Chem.StereoSpecified.Unspecified for x in Chem.FindPotentialStereo(m)
            ),
        )
    for ids in by_sm.values():
        if len(ids) > 1:
            for k in ids:
                flags[k].add("alias or duplicate structure: " + ", ".join(sorted(ids)))
    return {k: v for k, v in mols.items() if not flags[k]}, info


def parse(r):
    ep = norm(r["endpoint"])
    if ep in ("dc50", "pdc50") and not r["time"]:
        raise ValueError("missing exposure time")
    unit = norm(r["unit"])
    cell = r["value"].strip().replace("≤", "<=").replace("≥", ">=")
    m = re.fullmatch(
        r"(<=|>=|=|<|>)?\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?)\s*([a-zA-Z%µμ]*)", cell
    )
    if not m:
        raise ValueError("missing, qualitative or invalid value")
    rel, number, embedded = m.groups()
    if embedded:
        if unit and norm(embedded) != unit:
            raise ValueError("unit conflict")
        unit = norm(embedded)
    qualifier = r["relation"].replace("≤", "<=").replace("≥", ">=")
    if qualifier and rel and qualifier != rel:
        raise ValueError("qualifier conflict")
    rel = rel or qualifier or "="
    if rel not in ("=", "<", ">", "<=", ">="):
        raise ValueError("unknown qualifier")
    v = float(number)
    if not math.isfinite(v) or abs(v) > 1e100:
        raise ValueError("nonfinite value")
    if not ep:
        raise ValueError("missing endpoint")
    direction = norm(r["direction"])
    if ep in TITERS:
        if unit not in FACTORS or v <= 0 or direction not in ("", "lower"):
            raise ValueError("require positive concentration, recognized units and lower direction")
        v *= FACTORS[unit]
        if not 1e-50 <= v <= 1e50:
            raise ValueError("concentration out of range")
        return ep, "nM", rel, v, "lower", "log"
    if ep.startswith("p") and ep[1:] in TITERS:
        if unit not in ("", "log", "p") or direction not in ("", "higher"):
            raise ValueError("check pActivity scale")
        try:
            v = 10 ** (9 - v)
        except OverflowError:
            raise ValueError("pActivity out of range")
        if not 1e-50 <= v <= 1e50:
            raise ValueError("pActivity out of range")
        return ep[1:], "nM", rel.translate(str.maketrans("<>", "><")), v, "lower", "log"
    if not unit:
        raise ValueError("missing unit")
    if ep in PERCENT and unit != "%":
        raise ValueError("expected percent unit")
    if (
        ep in {"degradation", "inhibition", "activity", "viability", "remaining", "response"}
        and not r["dose"]
    ):
        raise ValueError("missing test concentration")
    if ep in {"degradation", "dmax"} and not r["time"]:
        raise ValueError("missing exposure time")
    if not direction and ep in ("degradation", "inhibition", "dmax"):
        direction = "higher"
    if direction not in ("lower", "higher"):
        raise ValueError("specify higher or lower direction")
    return ep, ("%" if unit == "%" else r["unit"]), rel, v, direction, "linear"


def summarize(rows, flags, config):
    groups = defaultdict(list)
    panels = {}
    for r in rows:
        try:
            ep, unit, rel, v, goal, scale = parse(r)
            if flags[r["id"]]:
                raise ValueError("identity held")
            if norm(r["qc"]) not in {"", "pass", "ok", "verified"}:
                raise ValueError("QC hold")
            if norm(r["replicate_type"]) not in {"", "independent", "summary"}:
                raise ValueError("summarize technical replicates separately")
            key = (ep, unit, goal, scale) + tuple(r[k] for k in CONTEXT)
            if key not in panels:
                panels[key] = dict(
                    panel=f"A{len(panels) + 1}",
                    endpoint=ep,
                    unit=unit,
                    goal=goal,
                    scale=scale,
                    **{k: r[k] for k in CONTEXT},
                    condition_note="" if r["assay"] else "assay unspecified; comparability provisional",
                )
            p = panels[key]["panel"]
            r.update(panel=p, normalized=v, qualifier=rel, status="eligible")
            groups[(p, r["id"])].append(r)
        except ValueError as e:
            r["status"] = str(e)
    summary = {}
    by_panel = {p["panel"]: p for p in panels.values()}
    for (p, k), rs in groups.items():
        mode = by_panel[p]["scale"]
        if len(rs) > 1:
            names = {r["replicate"] for r in rs}
            if (
                "" in names
                or len(names) != len(rs)
                or any(norm(r["replicate_type"]) != "independent" or r["qualifier"] != "=" for r in rs)
            ):
                for r in rs:
                    r["status"] = "hold: repeats require distinct independent IDs and exact values"
                continue
        vals = [r["normalized"] for r in rs]
        scores = [9 - math.log10(x) if mode == "log" else x for x in vals]
        mean = statistics.mean(scores)
        value = 10 ** (9 - mean) if mode == "log" and len(rs) > 1 else vals[0] if mode == "log" else mean
        summary[p, k] = dict(
            panel=p,
            id=k,
            value=value,
            relation=rs[0]["qualifier"],
            unit=by_panel[p]["unit"],
            n=len(rs),
            pActivity=mean if mode == "log" else None,
            sd_score=statistics.stdev(scores) if len(scores) > 1 else None,
            rows=", ".join(str(x["row"]) for x in rs),
            source_columns=", ".join(sorted({x["column"] for x in rs})),
        )
    return by_panel, summary
