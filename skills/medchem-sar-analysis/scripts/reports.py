"""Independent local views of the same result tables."""

import base64
import io
import json
import re
from pathlib import Path
from rdkit import Chem
from rdkit.Chem.Draw import rdMolDraw2D
from rdkit.Chem import rdDepictor
from docx import Document
from docx.shared import Pt, RGBColor
from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter


def images(data, mols, high):
    pictures = {}
    cores = {r["id"]: r.get("core") for r in data["Structures"]}

    def draw(k, site="", atoms=None):
        key = json.dumps([k, site, atoms], ensure_ascii=False)
        if key in pictures:
            return key
        mol = Chem.Mol(mols[k])
        if k in high and atoms is None:
            mol = Chem.Mol(high[k][0])
            atoms = high[k][1].get(site, [])
        for a in mol.GetAtoms():
            a.SetAtomMapNum(0)
        rdDepictor.Compute2DCoords(mol)
        if cores[k]:
            template = Chem.MolFromSmiles(cores[k])
            rdDepictor.Compute2DCoords(template)
            query = Chem.MolFromSmarts(cores[k])
            if query is not None and k in high:
                labels = {
                    a.GetIdx(): "R" + str(a.GetAtomMapNum())
                    for a in query.GetAtoms()
                    if a.GetAtomMapNum()
                }
                for match in mol.GetSubstructMatches(query, uniquify=False, maxMatches=128):
                    if all(match[i] in high[k][1].get(site_name, []) for i, site_name in labels.items()):
                        rdDepictor.GenerateDepictionMatching2DStructure(
                            mol, template, list(enumerate(match)), -1, True
                        )
                        break
        canvas = rdMolDraw2D.MolDraw2DCairo(580, 310)
        canvas.drawOptions().padding = 0.09
        canvas.drawOptions().setHighlightColour((0.98, 0.76, 0.36))
        canvas.DrawMolecule(mol, highlightAtoms=atoms or [])
        canvas.FinishDrawing()
        pictures[key] = canvas.GetDrawingText()
        return key

    standard = {k: draw(k) for k in mols}
    pairs = [[draw(r[t], r["site"], r.get("atoms_" + t)) for t in "ab"] for r in data["Pairs"]]
    return pictures, standard, pairs


def display(v):
    if isinstance(v, float):
        return f"{v:.4g}"
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    return "" if v is None else str(v)


def workbook(path, data, pics, standard):
    book = Workbook()
    book.remove(book.active)
    for name, rs in data.items():
        if name == "meta":
            continue
        sheet = book.create_sheet(name)
        headers = list(dict.fromkeys(k for r in rs for k in r))
        if name == "Structures":
            headers.insert(1, "drawing")
        if not rs:
            headers = ["No entries"]
        sheet.append(headers)
        for r in rs:
            sheet.append(
                [display(r[k]) if isinstance(r.get(k), (list, dict)) else r.get(k) for k in headers]
            )
            i = sheet.max_row
            if name == "Structures" and r["id"] in standard:
                im = Image(io.BytesIO(pics[standard[r["id"]]]))
                im.width, im.height = 186, 99
                sheet.add_image(im, f"B{i}")
                sheet.row_dimensions[i].height = 79
            for cell in next(sheet.iter_rows(min_row=i, max_row=i, max_col=len(headers))):
                if isinstance(cell.value, str):
                    cell.data_type = "s"
                cell.alignment = Alignment(vertical="center")
                if i % 2 == 0:
                    cell.fill = PatternFill("solid", fgColor="F0F7F7")
        for i, k in enumerate(headers, 1):
            sheet.column_dimensions[get_column_letter(i)].width = (
                29
                if k == "drawing"
                else min(55, max([14, len(k) + 4] + [len(display(r.get(k))) + 2 for r in rs[:100]]))
            )
            cell = sheet.cell(1, i)
            cell.fill = PatternFill("solid", fgColor="124D50")
            cell.font = Font(bold=True, color="FFFFFF")
        sheet.row_dimensions[1].height = 22
        sheet.freeze_panes = "B2"
        sheet.auto_filter.ref = sheet.dimensions
    book.save(path)


def narrative(d):
    m = d["meta"]
    yield 1, "SAR review • " + m["mode"]
    yield (
        0,
        f"{m['eligible_structures']} eligible structures, {m['verified_maps']} verified decompositions, {len(d['Measurements'])} measurements and {len(d['Pairs'])} matched effects. {len(d['Review'])} items to review.",
    )
    yield (
        0,
        "Directions describe the observed score. A positive Δp means a lower concentration. Linear changes are B minus A. Bounds, missing data and unmatched steps cannot establish a trend.",
    )
    if not d["Pairs"]:
        yield (
            0,
            "No matched effects. Check identity, conditions, panel overlap and core placement before drawing conclusions.",
        )
    if d["Reversals"]:
        yield 2, "Opposite directions across panels"
        yield (
            0,
            "Same pair and endpoint, different panels. Check assay conditions and uncertainty separately. See Reversals for the complete list.",
        )
        for r in sorted(
            d["Reversals"], key=lambda t: (t["endpoint"], t["unit"], -t["largest_abs_delta"])
        )[:6]:
            yield (
                0,
                f"{r['a']} → {r['b']} ({r['site']}, {r['endpoint']}). Score up: {r['score_up']}. Score down: {r['score_down']}.",
            )
    if d["Selectivity"]:
        yield 2, "Requested concentration ratios"
        for r in d["Selectivity"][:10]:
            yield 0, f"{r['id']}  {r['off']} / {r['on']} = {display(r['off_over_on'])} ({r['basis']})"
    if d["Objectives"]:
        yield (
            0,
            "Nondominated under the supplied objectives: "
            + (
                ", ".join(r["id"] for r in d["Objectives"] if r["status"] == "Pareto front")
                or "none with complete data"
            )
            + ".",
        )
    if d["History"]:
        yield 2, "Supplied sequence"
        for r in d["History"][:20]:
            yield (
                0,
                f"{r['step']}. {r['a']} → {r['b']} ({r['site']}, {r.get('panel', 'no panel')}): {r['effect']}. Do not assign a single cause to an unmatched step."
                if r["site"] == "not a matched step"
                else f"{r['step']}. {r['a']} → {r['b']} ({r['site']}, {r.get('panel', 'no panel')}): {r['effect']}.",
            )
    for p in d["Panels"]:
        pid = p["panel"]
        effects = [r for r in d["Pairs"] if r["panel"] == pid]
        if not effects:
            continue
        yield (
            2,
            " · ".join(
                filter(
                    None,
                    [
                        pid,
                        p["target"],
                        p["assay"],
                        p["endpoint"],
                        p["unit"],
                        p["cell"],
                        p["time"],
                        p["dose"],
                    ],
                )
            ),
        )
        if p["condition_note"]:
            yield 0, p["condition_note"]
        if m["mode"] == "hypothesis":
            yield (
                0,
                "Expected score "
                + m["config"]["expected"]
                + ". The anchor defines the edit. Only other backgrounds check transfer.",
            )
            for r in effects[:15]:
                yield (
                    0,
                    f"{r['a']} → {r['b']} ({r['role']}): {r['assessment']}, {r['effect']}, Δ = {display(r.get('delta', 'unresolved'))}.",
                )
        else:
            trends = [r for r in d["Trends"] if r["panel"] == pid]
            for t in sorted(trends, key=lambda x: x["interpretation"] != "opposing directions")[:8]:
                yield (
                    0,
                    f"{t['site']}  {t['before']} → {t['after']}  |  {t['interpretation']}. Positive: {t['positive_pairs'] or 'none'}. Negative: {t['negative_pairs'] or 'none'}. Ties: {t['ties']}. Bounded: {t['comparisons'] - t['exact']}.",
                )
        best = max(effects, key=lambda r: abs(r.get("delta", 0)))
        yield (
            0,
            f"Example {best['a']} → {best['b']}: {best['relation_a']}{display(best['value_a'])} → {best['relation_b']}{display(best['value_b'])} {p['unit']} (source records {best['rows_a']} and {best['rows_b']}). Calculated ΔcLogP {display(best['delta_cLogP'])}, ΔTPSA {display(best['delta_TPSA'])} Å². Check covariation before assigning a mechanism.",
        )
    for r in d["Cycles"][:3]:
        yield (
            0,
            f"{r['panel']} cycle {r['base']}, {r['a']}, {r['b']}, {r['ab']}: additive reference {display(r['additive_nm'])} nM vs observed {display(r['observed_nm'])} nM for {r['ab']}. Residual {display(r['residual'])} log units. Check repeat spread.",
        )
    yield 2, "Follow-up and scope"
    if any(t["positive"] and t["negative"] for t in d["Trends"]):
        yield (
            0,
            "The direction reverses across backgrounds. Repeat the contrasting pairs side by side before generalizing the edit.",
        )
    for r in d["Gaps"][:3]:
        yield (
            0,
            f"Check {r['panel']} / {r['missing']} ({r['proposed']}) against {r['observed']} to test additivity.",
        )
    if d["Cliffs"]:
        yield 0, "Inspect the original curves, sample identity and repeats for cliff candidates."
    yield (
        0,
        "Check Review, Panels and Source for ambiguous maps, incomplete conditions, missing uncertainty and excluded rows. Reported errors are preserved separately. No significance, causal mechanism or optimal candidate is inferred.",
    )
    yield (
        0,
        "This summary shows selected comparisons. Use sar.xlsx or analysis.json for all records. Cliffs, cycles, gaps and optional objectives describe the full input.",
    )


def export(folder, data, mols, high):
    encode = lambda obj: json.dumps(obj, ensure_ascii=False, allow_nan=False)
    (folder / "analysis.json").write_text(encode(data), encoding="utf-8")
    pics, standard, pairs = images(data, mols, high)
    workbook(folder / "sar.xlsx", data, pics, standard)
    doc = Document()
    doc.core_properties.author = ""
    doc.core_properties.comments = ""
    doc.styles["Normal"].font.size = Pt(11)
    md = []
    for n, line in narrative(data):
        if n:
            head = doc.add_heading(line, n)
            head.runs[0].font.color.rgb = RGBColor.from_string("104E51")
        else:
            doc.add_paragraph(line)
        md.append("#" * n + (" " if n else "") + re.sub(r"([\\\x60*_\[\]<>!|])", r"\\\1", line))
    doc.save(folder / "report.docx")
    (folder / "report.md").write_text("\n\n".join(md) + "\n", encoding="utf-8")
    payload = dict(
        data=data,
        pics={k: base64.b64encode(v).decode() for k, v in pics.items()},
        pairs=pairs,
        standard=standard,
    )
    template = Path(__file__).with_name("explorer.html").read_text(encoding="utf-8")
    (folder / "explorer.html").write_text(
        template.replace("__DATA__", encode(payload).replace("<", r"\u003c")), encoding="utf-8"
    )
