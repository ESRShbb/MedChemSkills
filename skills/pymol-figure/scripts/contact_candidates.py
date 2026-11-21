"""Map a PLIP XML report to one ligand in its original single-model PDB."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atoms(path):
    rows = {}
    models = 0
    for line in path.read_text(encoding="ascii").splitlines():
        if line.startswith("MODEL "):
            models += 1
        if line[:6].strip() not in ("ATOM", "HETATM"):
            continue
        i = int(line[6:11])
        check(i not in rows, "Repeated serial or multiple models")
        rows[i] = dict(
            serial=i,
            record=line[:6].strip(),
            name=line[12:16].strip(),
            alt=line[16].strip(),
            resn=line[17:20].strip(),
            chain=line[21].strip(),
            resi=line[22:27].strip(),
            xyz=[float(line[k : k + 8]) for k in (30, 38, 46)],
            element=line[76:78].strip(),
        )
    check(models <= 1 and rows, "Single-model PDB required")
    return rows


def residue(a):
    return ":".join(a[k] for k in ("resn", "chain", "resi"))


def center(group):
    return [sum(a["xyz"][i] for a in group) / len(group) for i in range(3)]


def endpoints(row, db, ligand, chains):
    groups = {k: [db[i] for i in row[k]] for k in ("lig", "prot", "water")}
    check(groups["lig"] and groups["prot"], "Missing molecular endpoint")
    for group in groups.values():
        check(len({a["serial"] for a in group}) == len(group), "Duplicate endpoint")
        check(
            all(not a["alt"] and a["element"] not in ("H", "D") for a in group),
            "Alternate location or hydrogen: review manually",
        )
    check(all(residue(a) == ligand for a in groups["lig"]), "Wrong ligand")
    ps = groups["prot"]
    check(
        len({residue(a) for a in ps}) == 1
        and all(a["record"] == "ATOM" and a["chain"] in chains for a in ps),
        "Wrong protein endpoint",
    )
    check(
        all(
            a["resn"] in ("HOH", "WAT", "DOD") and a["element"] == "O"
            for a in groups["water"]
        ),
        "Not a deposited water oxygen",
    )
    kind = row["kind"]
    check(
        kind
        in (
            "hydrogen_bond",
            "hydrophobic_interaction",
            "water_bridge",
            "pi_stack",
            "pi_cation_interaction",
            "salt_bridge",
        ),
        "Unsupported contact type",
    )
    check(len(groups["water"]) == int(kind == "water_bridge"), "Wrong number of waters")
    if kind in ("hydrogen_bond", "hydrophobic_interaction", "water_bridge"):
        check(len(ps) == len(groups["lig"]) == 1, "Expected atom pair")
    if kind == "pi_stack":
        check(min(len(ps), len(groups["lig"])) >= 3, "Missing ring atoms")
    if kind == "pi_cation_interaction":
        check(max(len(ps), len(groups["lig"])) >= 3, "Missing ring")
    return groups


def parse(xml, source, ligand, chains, expected_key=None):
    root = ET.parse(xml).getroot()
    db = atoms(source)
    sites = [
        s
        for s in root.findall("bindingsite")
        if ":".join(
            s.findtext("identifiers/" + k, "") for k in ("hetid", "chain", "position")
        )
        == ligand
    ]
    check(len(sites) == 1, "Expected exactly one ligand binding site in XML")
    rows = []
    for group in sites[0].find("interactions"):
        for e in group:
            get = e.findtext
            kind = e.tag
            partner = ":".join(get(k, "") for k in ("restype", "reschain", "resnr"))
            row = dict(
                id=f"{kind}:{e.get('id')}",
                kind=kind,
                partner=partner,
                lig=[],
                prot=[],
                water=[],
                origin="PLIP candidate",
                geometry={i.tag: i.text for i in e if not len(i)},
                mapped=False,
            )
            rows.append(row)
            try:
                check(get("reschain") in chains, "Partner chain outside selected scope")

                def one(k):
                    return [int(get(k))]

                if kind == "hydrophobic_interaction":
                    l, p = one("ligcarbonidx"), one("protcarbonidx")
                elif kind in ("hydrogen_bond", "water_bridge"):
                    w = kind == "water_bridge"
                    don, acc = (
                        one("donor_idx" if w else "donoridx"),
                        one("acceptor_idx" if w else "acceptoridx"),
                    )
                    l, p = (acc, don) if get("protisdon") == "True" else (don, acc)
                    row["water"] = one("water_idx") if w else []
                elif kind in ("pi_stack", "pi_cation_interaction", "salt_bridge"):
                    l, p = (
                        [int(i.text) for i in e.findall(k + "_idx_list/idx")]
                        for k in ("lig", "prot")
                    )
                else:
                    raise ValueError("Unsupported type; retained for review")
                row.update(lig=l, prot=p)
                gr = endpoints(row, db, ligand, chains)
                check(residue(gr["prot"][0]) == partner, "Protein residue mismatch")
                for k, v in gr.items():
                    if not v:
                        continue
                    pos = [float(e.findtext(k + "coo/" + a)) for a in "xyz"]
                    check(math.dist(center(v), pos) < 0.08, "Coordinate mismatch: " + k)
                row["atoms"] = {
                    k: [residue(a) + "/" + a["name"] for a in v] for k, v in gr.items()
                }
                row["mapped"] = True
            except (ValueError, TypeError, KeyError) as err:
                row["reason"] = str(err)
    perceived = sites[0].findtext("identifiers/inchikey")
    return dict(
        chemistry_checked=bool(expected_key and perceived == expected_key),
        expected_inchikey=expected_key,
        ligand_inchikey=perceived,
        source_sha256=digest(source),
        report_sha256=digest(xml),
        tool="PLIP",
        version=root.findtext("plipversion"),
        ligand=ligand,
        chains=chains,
        rows=rows,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("xml", type=Path)
    p.add_argument("ligand")
    p.add_argument("chains", help="Comma-separated author chain IDs")
    p.add_argument("output", type=Path)
    p.add_argument(
        "--expected-inchikey",
        help="Reference full InChIKey from the chemical dictionary",
    )
    a = p.parse_args()
    report = parse(a.xml, a.source, a.ligand, a.chains.split(","), a.expected_inchikey)
    write_report(report, a.output)


def write_report(report, output):
    output.mkdir(parents=True, exist_ok=False)
    (output / "candidates.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )
    write_tsv(output / "candidates.tsv", report["rows"])
    if len(report["chains"]) > 1:
        for chain in report["chains"]:
            token = (
                chain
                if chain.isascii() and chain.isalnum()
                else "hex-" + chain.encode().hex()
            )
            write_tsv(
                output / f"chain-{token}.tsv",
                [r for r in report["rows"] if r["partner"].split(":")[1] == chain],
            )


def write_tsv(path, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(
            (
                "candidate",
                "partner",
                "mapped",
                "ligand atoms",
                "protein atoms",
                "water",
                "rule",
                "reported geometry",
                "reason",
            )
        )
        for r in rows:
            names = r.get("atoms", {})
            w.writerow(
                [
                    r["id"],
                    r["partner"],
                    r["mapped"],
                    *(";".join(names.get(k, [])) for k in ("lig", "prot", "water")),
                    r.get("rule", r["kind"]),
                    json.dumps(r["geometry"]),
                    r.get("reason", ""),
                ]
            )


if __name__ == "__main__":
    main()
