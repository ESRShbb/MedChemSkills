"""Profile one coordinate-bound ligand using CCD chemistry and ProLIF geometry."""

import argparse
import math
from pathlib import Path
from contact_candidates import (
    center,
    atoms,
    check,
    digest,
    endpoints,
    residue,
    write_report,
)

TYPES = {
    "ImplicitHBAcceptor": "hydrogen_bond",
    "ImplicitHBDonor": "hydrogen_bond",
    "Hydrophobic": "hydrophobic_interaction",
    "FaceToFace": "pi_stack",
    "EdgeToFace": "pi_stack",
    "CationPi": "pi_cation_interaction",
    "PiCation": "pi_cation_interaction",
}


def profile(source, ccd, ligand, chains, altloc=None):
    import gemmi
    import prolif as plf
    from rdkit import Chem, rdBase
    from rdkit.Geometry import Point3D

    db = atoms(source)
    ls = [
        a
        for a in db.values()
        if residue(a) == ligand and a["element"] not in ("H", "D")
    ]
    by = {a["name"]: a for a in ls}
    check(
        ls and len(by) == len(ls) and all(not a["alt"] for a in ls),
        "Unresolved ligand alternate locations or identity",
    )
    block = gemmi.cif.read_file(str(ccd)).sole_block()
    check(block.find_value("_chem_comp.id") == ls[0]["resn"], "Incorrect CCD component")
    m = Chem.RWMol()
    idx = {}
    serials = []
    xyz = []
    for name, el, charge in block.find(
        "_chem_comp_atom.", ["atom_id", "type_symbol", "charge"]
    ):
        name = gemmi.cif.as_string(name)
        if el in ("H", "D"):
            continue
        a = by[name]
        check(a["element"].upper() == el.upper(), "Element mismatch")
        at = Chem.Atom(el.capitalize())
        at.SetFormalCharge(int(charge))
        idx[name] = m.AddAtom(at)
        xyz.append(a["xyz"])
        serials.append(a["serial"])
    check(len(idx) == len(ls), "CCD and coordinate atom sets differ")
    for a, b, order in block.find(
        "_chem_comp_bond.", ["atom_id_1", "atom_id_2", "value_order"]
    ):
        a, b = map(gemmi.cif.as_string, (a, b))
        if a in idx and b in idx:
            m.AddBond(
                idx[a],
                idx[b],
                {
                    "SING": Chem.BondType.SINGLE,
                    "DOUB": Chem.BondType.DOUBLE,
                    "TRIP": Chem.BondType.TRIPLE,
                    "AROM": Chem.BondType.AROMATIC,
                }[order],
            )
    mol = m.GetMol()
    Chem.SanitizeMol(mol)
    conf = Chem.Conformer(len(idx))
    for i, pos in enumerate(xyz):
        conf.SetAtomPosition(i, Point3D(*pos))
    mol.AddConformer(conf)
    Chem.AssignStereochemistryFrom3D(mol)
    key = Chem.MolToInchiKey(mol)
    known = {
        gemmi.cif.as_string(v)
        for typ, v in block.find("_pdbx_chem_comp_descriptor.", ["type", "descriptor"])
        if typ.lower() == "inchikey"
    }
    check(
        key in known,
        "CCD/InChIKey mismatch (including stereochemistry); do not infer contacts",
    )
    lig = plf.Molecule.from_rdkit(mol)
    lines = [
        s
        for s in source.read_text(encoding="ascii").splitlines()
        if s.startswith("ATOM  ") and s[21].strip() in chains
    ]
    check(
        lines and (all(not s[16].strip() for s in lines) or altloc),
        "Choose a receptor --altloc explicitly",
    )
    check(altloc is None or len(altloc) == 1, "Invalid alternate ID")
    alternatives = {s[17:27] for s in lines if s[16].strip()}
    selected = {s[17:27] for s in lines if s[16] == altloc}
    check(alternatives <= selected, "Missing chosen alternates at some residues")
    lines = [
        s[:16] + " " + s[17:] for s in lines if not s[16].strip() or s[16] == altloc
    ]
    prot = Chem.MolFromPDBBlock("\n".join(lines) + "\nEND\n", removeHs=True)
    check(prot is not None, "RDKit could not read receptor")
    pids = [a.GetPDBResidueInfo().GetSerialNumber() for a in prot.GetAtoms()]
    pm = plf.Molecule.from_rdkit(prot)
    fp = plf.Fingerprint(list(TYPES), count=True)
    hits = fp.generate(lig, pm, metadata=True)
    rows = []
    counts = {}
    for pair, gr in sorted(hits.items(), key=lambda x: str(x[0])):
        for typ, items in gr.items():
            for h in items:
                ind = h["parent_indices"]
                l = [serials[i] for i in ind["ligand"]]
                p = [pids[i] for i in ind["protein"]]
                kind = TYPES[typ]
                counts[kind] = counts.get(kind, 0) + 1
                row = dict(
                    id=f"{kind}:{counts[kind]}",
                    kind=kind,
                    partner=residue(db[p[0]]),
                    lig=l,
                    prot=p,
                    water=[],
                    origin="ProLIF candidate",
                    geometry={
                        k: v
                        for k, v in h.items()
                        if k not in ("indices", "parent_indices")
                    },
                    rule=typ,
                    mapped=False,
                )
                rows.append(row)
                try:
                    groups = endpoints(row, db, ligand, chains)
                    distance = math.dist(center(groups["lig"]), center(groups["prot"]))
                    check(
                        abs(distance - h["distance"]) < 0.04,
                        "Source atom mapping disagrees with reported distance",
                    )
                    row["atoms"] = {
                        k: [residue(a) + "/" + a["name"] for a in g]
                        for k, g in groups.items()
                    }
                    row["mapped"] = True
                except ValueError as err:
                    row["reason"] = str(err)
    return dict(
        tool="ProLIF",
        version=plf.__version__,
        rdkit=rdBase.rdkitVersion,
        source_sha256=digest(source),
        ccd_sha256=digest(ccd),
        ligand_inchikey=key,
        chemistry_checked=True,
        altloc=altloc,
        ligand=ligand,
        chains=chains,
        rows=rows,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("ccd", type=Path)
    p.add_argument("ligand")
    p.add_argument("chains")
    p.add_argument("output", type=Path)
    p.add_argument("--altloc")
    a = p.parse_args()
    write_report(
        profile(a.source, a.ccd, a.ligand, a.chains.split(","), a.altloc), a.output
    )
