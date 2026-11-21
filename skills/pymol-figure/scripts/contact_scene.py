"""Create a ligand-first PyMOL scene from specified or candidate contacts."""

import argparse
import json
import math
from pathlib import Path
from contact_candidates import atoms, center, check, digest, endpoints, residue
from scene_state import open_instance, snapshot


COLORS = {
    "hydrogen_bond": "teal",
    "water_bridge": "marine",
    "pi_stack": "violet",
    "pi_cation_interaction": "violet",
    "salt_bridge": "magenta",
    "hydrophobic_interaction": "gray60",
}


def examples(rows, limit=4):
    # Favor readable, diverse panels; this is not a confidence score.
    picked = []
    available = [r for r in rows if r["mapped"]]
    seen = set()
    types = set()
    chains = set()
    while available and len(picked) < limit:
        available.sort(
            key=lambda r: (
                r["partner"].split(":")[1] in chains,
                r["kind"] in types,
                r["kind"] == "hydrophobic_interaction",
                r["partner"] in seen,
            )
        )
        r = available.pop(0)
        picked.append(r)
        types.add(r["kind"])
        seen.add(r["partner"])
        chains.add(r["partner"].split(":")[1])
    return picked


def draw(source, config, output, table=None):
    cfg = json.loads(config.read_text(encoding="utf8"))
    h = digest(source)
    check(cfg["source_sha256"] == h, "Input hash mismatch")
    db = atoms(source)
    lig = cfg["ligand"]
    chains = cfg["chains"]
    reports = []
    check(
        bool(cfg.get("source")) and len(chains) == len(set(chains)) and chains,
        "Source and partner chains required",
    )
    l = [a for a in db.values() if residue(a) == lig]
    check(
        l and not any(a["alt"] for a in l),
        "Missing ligand or alternate ligand positions",
    )
    mode = "candidate" if table else "specified"
    tool = None
    if table:
        t = json.loads(table.read_text(encoding="utf8"))
        check(
            (h, lig, chains) == (t["source_sha256"], t["ligand"], t["chains"]),
            "Candidate table identity mismatch",
        )
        check(
            t.get("chemistry_checked") is True,
            "Candidate ligand chemistry was unverified or differs from the reference",
        )
        tool = {
            k: t[k]
            for k in (
                "tool",
                "version",
                "report_sha256",
                "ccd_sha256",
                "ligand_inchikey",
                "altloc",
            )
            if k in t
        }
        lookup = {r["id"]: r for r in t["rows"] if r["mapped"]}
        rows = (
            [lookup[i] for i in cfg["show"]] if "show" in cfg else examples(t["rows"])
        )
        check("contacts" not in cfg, "Do not mix evidence modes")
    else:
        rows = cfg["contacts"]
        check(
            all(
                r.get("origin") in ("literature", "user-specified")
                and r.get("evidence")
                for r in rows
            ),
            "Specify provenance for each contact",
        )
    check(len({r["id"] for r in rows}) == len(rows), "Duplicate contact ID")
    output.mkdir(parents=True, exist_ok=False)
    labels = {}
    objects = []

    def sel(ls):
        return "structure_obj and id " + "+".join(str(a["serial"]) for a in ls)

    with open_instance() as p:
        c = p.cmd
        c.load(str(source), "structure_obj")
        baseline = snapshot(c)["structure_obj"]
        check(c.count_atoms("structure_obj") == len(db), "Unexpected loaded atom count")
        c.set("auto_zoom", 0)
        c.set("max_threads", 3)
        c.hide("everything")
        c.bg_color("white")
        c.set("ray_opaque_background", 1)
        c.set("ray_shadows", 0)
        c.set("orthoscopic", 1)
        c.set("depth_cue", 0)
        c.set("specular", 0.15)
        c.set("stick_radius", 0.16)
        c.set("label_color", "black")
        c.set("label_size", 20)
        c.set("label_outline_color", "white")
        c.set("float_labels", 1)
        c.set("label_font_id", 7)
        c.set("dash_width", 3)
        protein = [
            a for a in db.values() if a["record"] == "ATOM" and a["chain"] in chains
        ]
        check(protein, "Missing protein")
        c.select("depicted_protein", sel(protein))
        c.show("cartoon", "depicted_protein")
        c.color("gray85", "depicted_protein")
        c.set("cartoon_transparency", 0.86)
        c.select("depicted_ligand", sel(l))
        c.show("sticks", "depicted_ligand and not hydro")
        c.color("tv_orange", "depicted_ligand and elem C")
        c.set("stick_radius", 0.25, "depicted_ligand")
        c.viewport(1400, 960)
        if "view" in cfg:
            c.set_view(cfg["view"])
        else:
            c.orient("depicted_ligand")
        focus = set(a["serial"] for a in l)
        for n, r in enumerate(rows):
            gr = endpoints(r, db, lig, chains)
            pr = residue(gr["prot"][0])
            chain = gr["prot"][0]["chain"]
            rs = [
                a
                for a in db.values()
                if residue(a) == pr and a["record"] == "ATOM" and not a["alt"]
            ]
            c.show("sticks", "(" + sel(rs) + ") and not hydro")
            c.color(
                cfg.get("chain_colors", {}).get(
                    chain, "palegreen" if chain == chains[0] else "lightblue"
                ),
                "(" + sel(rs) + ") and elem C",
            )
            labels[pr] = next((a for a in rs if a["name"] == "CA"), gr["prot"][0])
            focus.update(a["serial"] for a in gr["prot"] + gr["water"])
            geom = []

            def endpoint(key):
                g = gr[key]
                s = sel(g)
                m = c.get_model(s)
                check(len(m.atom) == len(g), "Atom mapping count mismatch")
                by = {a.id: a for a in m.atom}
                check(
                    all(
                        a["serial"] in by
                        and by[a["serial"]].name == a["name"]
                        and math.dist(by[a["serial"]].coord, a["xyz"]) < 0.002
                        for a in g
                    ),
                    "Source atom mismatch",
                )
                if len(g) == 1:
                    return s
                obj = f"center_{n}_{key}"
                c.pseudoatom(obj, pos=center(g))
                c.hide("everything", obj)
                objects.append(obj)
                return obj

            a, b = endpoint("lig"), endpoint("prot")
            pairs = [(a, b)]
            if gr["water"]:
                w = endpoint("water")
                c.show("spheres", w)
                c.set("sphere_scale", 0.25, w)
                c.color("red", w)
                pairs = [(a, w), (w, b)]
            for j, (aa, bb) in enumerate(pairs):
                if r["kind"] == "hydrophobic_interaction":
                    geom.append(c.get_distance(aa, bb))
                    continue
                name = f"edge_{n}_{j}"
                d = c.distance(name, aa, bb)
                geom.append(d)
                c.color(COLORS[r["kind"]], name)
                objects.append(name)
                if not cfg.get("distance_labels", False):
                    c.hide("labels", name)
            reports.append(
                dict(
                    id=r["id"],
                    kind=r["kind"],
                    origin=r["origin"],
                    evidence=r.get("evidence"),
                    atoms={
                        k: [residue(a) + "/" + a["name"] for a in v]
                        for k, v in gr.items()
                    },
                    distances_A=geom,
                    partner=pr,
                    rule=r.get("rule", r["kind"]),
                    geometry=r.get("geometry", {}),
                )
            )
        for elem, color in [
            ("N", "blue"),
            ("O", "red"),
            ("S", "yellow"),
            ("Cl", "green"),
            ("F", "palecyan"),
        ]:
            c.color(color, "structure_obj and elem " + elem)
        c.zoom(sel([db[i] for i in focus]), buffer=4)
        c.clip("slab", 60)
        from pymol.cgo import BEGIN, LINES, COLOR, VERTEX, END

        # Place editable labels in open space in the screen plane. A thin gray
        # leader connects the label to its source CA; interaction lines are dashed.
        view = c.get_view()
        right = view[0:9:3]
        up = view[1:9:3]

        def project(pos):
            return [sum(a * b for a, b in zip(pos, v)) for v in (right, up)]

        occupied = [project(a["xyz"]) for a in l]
        for row in rows:
            occupied.extend(project(db[i]["xyz"]) for i in row["prot"])
        placed = []
        label_names = []
        for j, (pr, a) in enumerate(labels.items()):
            start = a["xyz"]
            xy = project(start)
            opts = [
                (d * math.cos(k * math.pi / 12), d * math.sin(k * math.pi / 12))
                for d in (2.8, 3.8)
                for k in range(24)
            ]

            def score(o):
                x, y = xy[0] + o[0], xy[1] + o[1]
                clear = min(
                    math.hypot((x - b[0]) * 0.6, y - b[1]) for b in occupied + placed
                )
                return min(clear, 3.5) - 0.08 * math.hypot(*o)

            dx, dy = cfg.get("label_offsets", {}).get(pr, max(opts, key=score))
            placed.append((xy[0] + dx, xy[1] + dy))
            pos = [start[k] + dx * right[k] + dy * up[k] for k in range(3)]
            obj = f"residue_label_{j}"
            label = f"{a['resn'].title()}{a['resi']} ({a['chain']})"
            c.pseudoatom(obj, pos=pos, label=label)
            c.hide("nonbonded", obj)
            c.set("label_size", 32, obj)
            c.set("label_position", [0, 0, 0], obj)
            label_names.append(label)
            objects.append(obj)
            leader = f"label_leader_{j}"
            c.load_cgo(
                [
                    BEGIN,
                    LINES,
                    COLOR,
                    0.47,
                    0.52,
                    0.54,
                    VERTEX,
                    *start,
                    VERTEX,
                    *pos,
                    END,
                ],
                leader,
            )
            objects.append(leader)
        c.zoom(
            "("
            + sel([db[i] for i in focus])
            + ")"
            + (" or residue_label_*" if labels else ""),
            buffer=2.0,
            complete=1,
        )
        c.clip("slab", 60)
        c.deselect()
        c.scene("Contacts", "store")
        c.save(str(output / "contacts.pse"))
        c.png(str(output / "contacts.png"), 1400, 960, ray=1)
    with open_instance() as p:
        c = p.cmd
        c.load(str(output / "contacts.pse"))
        check(
            snapshot(c)["structure_obj"] == baseline
            and "Contacts" in c.get_scene_list()
            and set(objects) <= set(c.get_names("objects")),
            "Reopened scene mismatch",
        )
        seen = []
        c.iterate("all", "seen.append(label) if label else None", space={"seen": seen})
        check(
            sorted(seen) == sorted(label_names), "Reopened residue label count mismatch"
        )
    check(digest(source) == h, "Source modified")
    from PIL import Image

    with Image.open(output / "contacts.png") as im:
        im.load()
        check(
            im.size == (1400, 960) and im.convert("L").getextrema()[0] < 160,
            "Blank or incomplete export",
        )
    report = dict(
        source=cfg["source"],
        source_sha256=h,
        mode=mode,
        ligand=lig,
        tool=tool,
        displayed=reports,
        reopened=True,
    )
    (output / "displayed.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf8"
    )
    (output / "caption.txt").write_text(
        f"{lig}; {mode} contacts. "
        + (
            f"{tool['tool']} geometry candidates, not independently established. "
            if table
            else "Evidence is recorded per contact. "
        )
        + ("No mapped candidates displayed. " if not rows else "")
        + "Distances in angstroms: heavy atoms, water legs or group centers according to contact type. Hydrophobic neighbors shown without lines. See displayed.json for identities and sources.\n",
        encoding="utf8",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("config", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--table", type=Path)
    a = p.parse_args()
    draw(a.source, a.config, a.output, a.table)
