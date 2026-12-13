"""Build a one-spectrum-per-page Word document from reviewed inputs."""

import argparse
from pathlib import Path
import io
import hashlib
import json
import re
import zipfile
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from PIL import Image
import numpy as np

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"

ORDER = ["记录", "1H", "13C", "19F", "IR", "HRMS", "HPLC"]
MODTEXT = {"记录": "原始实验记录", "IR": "IR", "HRMS": "HRMS", "HPLC": "HPLC"}
SUP = {"1H": ("1", "H NMR"), "13C": ("13", "C NMR"), "19F": ("19", "F NMR")}
CROP_KINDS = {"记录", "HRMS"}
CX = 5292000  # 14.7 cm
# 裁切框外一行/一列仍有连续墨迹的判定：墨迹占比 > 2% 且连续段 >= 2% 画幅
EDGE_INK_LIMIT = 0.02
# 超高页自动降宽：保持纵横比，把图片高度压到 CY_MAX_CM 以内，避免纵向溢出成两页
CY_MAX_CM = 24.2
CY_MAX_EMU = int(CY_MAX_CM * 360000)
# 记录页顶端裁切：色带=顶部薄横条，内容=其余连通块
BAND_LIM_FRAC = 0.15  # 只在顶部 15% 内找色带
BAND_WIDE_FRAC = 0.20  # 色带至少横跨 20% 版面
BAND_TOP_FRAC = 0.05  # 色带顶点必须落在大图前 5% 内
BAND_THIN_FRAC = 0.03  # 色带自身高度不超过 3%
BAND_GAP_FRAC = 0.003  # 色带与内容之间至少留出的空档
BAND_CUT_CAP_FRAC = 0.12  # 顶端裁切上限，超过就放弃这段裁切

MOD_ALT = (
    r"原始实验记录|¹H\s*NMR|1H\s*NMR|¹³C\s*NMR|13C\s*NMR|"
    r"¹⁹F\s*NMR|19F\s*NMR|IR|HRMS|HPLC"
)
MOD_GROUP = "(?:" + MOD_ALT + r")"
MOD_NOTE = r"(?:（(?P<note>[^）]*)）)?"
# 模态段（可带尾注，如 （待补）（续页））
TAIL_RE = re.compile(r"^(?P<mod>" + MOD_ALT + r")(?:（(?P<note>[^）]*)）)?$")
# F 类：未编号：<编号+说明>（实验本x-x），模态
ANNEX_RE = re.compile(
    r"^未编号[：:]\s*(?P<head>[^（）]+?)（(?P<exp>[^（）]+)）\s*[，,、]?\s*(?P<tail>.*)$"
)
# E 类：<编号> 前序原始实验记录（实验本x-x）
PRE_RE = re.compile(r"^(?P<cid>\S+)\s+前序原始实验记录\s*（(?P<exp>[^（）]+)）$")
# A/B/C 类：<编号>（实验本x-x） 模态 或 ，模态；编号可带 （demo） 这类括注，须以模态收尾
STD_RE = re.compile(
    r"^(?P<head>.+?)（(?P<exp>[^（）]+)）\s*[，,、]?\s*(?P<tail>" + MOD_GROUP + r"(?:（[^）]*）)?)$"
)
# D 类：<编号> 模态（无实验本号）
PLAIN_RE = re.compile(r"^(?P<cid>\S+)\s+(?P<tail>" + MOD_GROUP + r"(?:（[^）]*）)?)$")
KIND_OF = {}
for _kind, _mod in [
    ("记录", "原始实验记录"),
    ("1H", "¹H NMR"),
    ("1H", "1H NMR"),
    ("13C", "¹³C NMR"),
    ("13C", "13C NMR"),
    ("19F", "¹⁹F NMR"),
    ("19F", "19F NMR"),
    ("IR", "IR"),
    ("HRMS", "HRMS"),
    ("HPLC", "HPLC"),
]:
    KIND_OF[_mod.replace(" ", "")] = _kind

NS = (
    'xmlns:wpc="http://schemas.microsoft.com/office/word/2010/wordprocessingCanvas" '
    'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
    'xmlns:o="urn:schemas-microsoft-com:office:office" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
    'xmlns:v="urn:schemas-microsoft-com:vml" '
    'xmlns:wp14="http://schemas.microsoft.com/office/word/2010/wordprocessingDrawing" '
    'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
    'xmlns:w10="urn:schemas-microsoft-com:office:word" '
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" '
    'xmlns:w15="http://schemas.microsoft.com/office/word/2012/wordml" '
    'xmlns:w16cex="http://schemas.microsoft.com/office/word/2018/wordml/cex" '
    'xmlns:w16cid="http://schemas.microsoft.com/office/word/2016/wordml/cid" '
    'xmlns:w16="http://schemas.microsoft.com/office/word/2018/wordml" '
    'xmlns:w16se="http://schemas.microsoft.com/office/word/2015/wordml/symex" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" '
    'mc:Ignorable="w14 w15 w16se w16cid w16 w16cex"'
)
ROOT = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n<w:document ' + NS + ">"
FONT = '<w:rFonts w:ascii="Times New Roman" w:eastAsia="宋体" w:hAnsi="Times New Roman"/>'
FONT_HINT = (
    '<w:rFonts w:ascii="Times New Roman" w:eastAsia="宋体" w:hAnsi="Times New Roman" w:hint="eastAsia"/>'
)
SZ = '<w:sz w:val="24"/><w:szCs w:val="28"/>'
# 分页符段落：默认贴网格会占满一整行高度，个别超高页会因此溢出成两页，故压到最小行高
PAGEBREAK = (
    '<w:p><w:pPr><w:widowControl/><w:snapToGrid w:val="0"/>'
    '<w:spacing w:line="1" w:lineRule="exact"/></w:pPr>'
    '<w:r><w:br w:type="page"/></w:r></w:p>'
)


def norm_exp(exp):
    exp = exp.strip()
    return exp[3:].strip() if exp.startswith("实验本") else exp


def split_tail(tail):
    """拆模态段，返回 (kind, note, 原文)。识别不了时 kind 为 None。"""
    tail = re.sub(r"^[\s，,、]+", "", tail.strip()).strip()
    m = TAIL_RE.match(tail)
    if not m:
        return None, "", tail
    return KIND_OF.get(m.group("mod").replace(" ", "")), (m.group("note") or "").strip(), tail


def split_head(head):
    """拆编号字段，返回 (化合物编号, 附加说明, 编号括注)。"""
    base = re.split(r"[ （]", head, maxsplit=1)[0]
    rest = head[len(base) :]
    extra = ""
    while rest.startswith("（"):
        close = rest.find("）")
        if close < 0:
            break
        extra += rest[: close + 1]
        rest = rest[close + 1 :]
    return base, rest.strip(), extra


def parse_caption(text):
    """把合册题注拆成字段；识别不了返回 None。

    A/B/C 类 <编号>（实验本x-x） 模态（合册里「实验本」与全角逗号可有可无）
    D 类   <编号> 模态，无实验本号
    E 类   <编号> 前序原始实验记录（实验本x-x）
    F 类   未编号：<编号><说明>（实验本x-x），模态
    """
    t = re.sub(r"\s+", " ", text.strip())
    m = ANNEX_RE.match(t)
    if m:
        kind, note, _ = split_tail(m.group("tail"))
        return dict(
            cls="F",
            cid_raw="",
            head=m.group("head").strip(),
            desc="",
            extra="",
            exp=norm_exp(m.group("exp")),
            kind=kind,
            note=note,
        )
    m = PRE_RE.match(t)
    if m:
        return dict(
            cls="E",
            cid_raw=m.group("cid"),
            head=m.group("cid"),
            desc="前序原始实验记录",
            extra="",
            exp=norm_exp(m.group("exp")),
            kind="记录",
            note="",
        )
    m = STD_RE.match(t)
    if m:
        head = m.group("head").strip()
        base, desc, extra = split_head(head)
        kind, note, _ = split_tail(m.group("tail"))
        return dict(
            cls="ABC",
            cid_raw=base,
            head=head,
            desc=desc,
            extra=extra,
            exp=norm_exp(m.group("exp")),
            kind=kind,
            note=note,
        )
    m = PLAIN_RE.match(t)
    if m:
        kind, note, _ = split_tail(m.group("tail"))
        return dict(
            cls="D",
            cid_raw=m.group("cid"),
            head=m.group("cid"),
            desc="",
            extra="",
            exp="",
            kind=kind,
            note=note,
        )
    return None


def caption_iden(e):
    """题注里加粗的编号部分（附加页含说明，编号括注一并加粗）。"""
    if e["cls"] == "E":
        return e["cid"]
    return e["cid"] + ((" " + e["desc"]) if e["desc"] else "") + e.get("extra", "")


def caption_text(e):
    """生成的题注纯文本；核磁上标数字按正体连写，与 docx 文字一致。"""
    if e["cls"] == "E":
        return "%s %s（实验本%s）" % (e["cid"], e["desc"], e["exp"])
    s = caption_iden(e)
    if e["exp"]:
        s += "（实验本%s）" % e["exp"]
    if e["kind"] in SUP:
        s += " " + SUP[e["kind"]][0] + SUP[e["kind"]][1]
    else:
        s += " " + MODTEXT[e["kind"]]
    if e["note"]:
        s += "（%s）" % e["note"]
    return s


def read_atlas_pages(path):
    """按文档顺序返回 (pages, skipped)。

    pages 每项: cls / cid / desc / extra / exp / kind / note / media / para / raw
    未编号页（F 类）按最长编号前缀挂到所属化合物。
    """
    z = zipfile.ZipFile(path)
    doc = ET.fromstring(z.read("word/document.xml"))
    rels = {}
    for rel in ET.fromstring(z.read("word/_rels/document.xml.rels")):
        rels[rel.get("Id")] = rel.get("Target")
    body = doc.find(W + "body")
    paras = list(body.iter(W + "p"))
    items, skipped = [], []
    for i, para in enumerate(paras):
        if len(list(para.iter(A + "blip"))) > 1:
            skipped.append(dict(para=i, why="multiple-images"))
        text = "".join(t.text or "" for t in para.iter(W + "t")).strip()
        if not text:
            continue
        parsed = parse_caption(text)
        if not parsed:
            m = re.fullmatch(r"(.+?)\s+(1H NMR|13C NMR|19F NMR|IR|HRMS|HPLC|Record)", text)
            if m:
                parsed = dict(
                    cid_raw=m[1],
                    cls="D",
                    kind=m[2].replace(" NMR", "").replace("Record", "记录"),
                    desc="",
                    exp="",
                    extra="",
                    note="",
                )
        if parsed is None:
            skipped.append(dict(para=i, text=text[:80], why="not-caption"))
            continue
        blip = None
        own = para.find(".//" + A + "blip")
        if own is not None:
            blip = rels.get(own.get(R + "embed"))
        else:
            for j in range(i + 1, min(i + 4, len(paras))):
                if any(t.text and t.text.strip() for t in paras[j].iter(W + "t")):
                    break
                b = paras[j].find(".//" + A + "blip")
                if b is not None:
                    blip = rels.get(b.get(R + "embed"))
                    break
        if blip is None:
            skipped.append(dict(para=i, text=text[:80], why="no-image"))
            continue
        if parsed["kind"] is None:
            skipped.append(dict(para=i, text=text[:80], why="unknown-modality"))
            continue
        parsed.update(media="word/" + blip, para=i, raw=text)
        items.append(parsed)

    if len(list(body.iter(A + "blip"))) != len(items):
        skipped.append(dict(why="unpaired-image"))
    z.close()
    known = sorted({e["cid_raw"] for e in items if e["cls"] != "F"}, key=len, reverse=True)
    pages = []
    for e in items:
        if e["cls"] == "F":
            head = e["head"]
            hit = next((c for c in known if head.startswith(c)), None)
            if hit is None:
                skipped.append(dict(para=e["para"], text=e["raw"][:80], why="annex-unresolved"))
                continue
            e = dict(e, cid=hit, desc=head[len(hit) :].strip())
            if not e["desc"]:
                skipped.append(dict(para=e["para"], text=e["raw"][:80], why="annex-empty-desc"))
        else:
            e = dict(e, cid=e["cid_raw"])
        pages.append(e)
    pages.sort(key=lambda e: e["para"])
    return pages, skipped


def build_plan(pages, start=None, wanted=None):
    """按合册文档顺序分组成化合物页组；附加页（说明段）排在本化合物原始实验记录之前。"""
    groups, index = [], {}
    for e in pages:
        if e["cid"] not in index:
            index[e["cid"]] = len(groups)
            groups.append([e["cid"], []])
        groups[index[e["cid"]]][1].append(e)
    rank = {k: i for i, k in enumerate(ORDER)}
    plan = []
    for cid, entries in groups:
        annex = sorted([e for e in entries if e["desc"]], key=lambda e: e["para"])
        main = [e for e in entries if not e["desc"]]
        main.sort(key=lambda e: (rank[e["kind"]], e["para"]))
        plan.append((cid, annex + main))
    if start is not None:
        pos = next((i for i, (cid, _) in enumerate(plan) if cid == start), None)
        if pos is None:
            raise SystemExit("合册里找不到起始编号 %s" % start)
        plan = plan[pos:]
    if wanted:
        by = dict(plan)
        missing = [c for c in wanted if c not in by]
        if missing:
            print("缺少这些化合物:", missing)
            return None
        plan = [(c, by[c]) for c in wanted]
    return plan


def row_runs(row):
    """一行里连续墨迹段的位置，返回 (起, 止) 列表。"""
    idx = np.flatnonzero(row)
    if len(idx) == 0:
        return []
    cuts = np.flatnonzero(np.diff(idx) > 1)
    starts = np.r_[0, cuts + 1]
    ends = np.r_[cuts, len(idx) - 1]
    return [(int(idx[a]), int(idx[b])) for a, b in zip(starts, ends)]


def ink_blocks(ink, lim):
    """按行把墨迹段连成连通块，返回 [min_row, max_row, min_col, max_col]。"""
    parent, info, prev, nid = {}, {}, [], 0

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for y in range(lim):
        cur = []
        for a, b in row_runs(ink[y]):
            nid += 1
            parent[nid] = nid
            info[nid] = (y, a, b)
            for pid, pa, pb in prev:
                if pa <= b and a <= pb:
                    ra, rb = find(pid), find(nid)
                    if ra != rb:
                        parent[max(ra, rb)] = min(ra, rb)
            cur.append((nid, a, b))
        prev = cur
    blocks = {}
    for rid, (r0, c0, c1) in info.items():
        root = find(rid)
        blk = blocks.setdefault(root, [r0, r0, c0, c1])
        blk[0] = min(blk[0], r0)
        blk[1] = max(blk[1], r0)
        blk[2] = min(blk[2], c0)
        blk[3] = max(blk[3], c1)
    return list(blocks.values())


def top_band_cut(gray):
    """记录页顶端该裁到哪一行：停在顶部扫描色带之后第一块内容之上。

    色带 = 顶部 5% 内、横跨 >=20% 版面、自身不超过 3% 高 的连通块
    （扫描仪的色条/暗带）。其余连通块一律算内容，取最早出现的一块作为裁切点。
    色带与内容之间没有留白（内容压在色带上）时返回 None，宁可不裁也不切到笔迹。
    """
    h, w = gray.shape
    lim = max(8, int(BAND_LIM_FRAC * h))
    blocks = ink_blocks(gray < 235, lim)
    if not blocks:
        return None
    seeds = [
        b
        for b in blocks
        if (b[3] - b[2] + 1) >= BAND_WIDE_FRAC * w
        and b[0] <= BAND_TOP_FRAC * h
        and (b[1] - b[0] + 1) <= BAND_THIN_FRAC * h
    ]
    if not seeds:
        return None
    band_end = max(b[1] for b in seeds)
    others = [b[0] for b in blocks if b not in seeds]
    if not others:
        return None
    cut = min(others)
    if cut <= band_end + max(2, int(BAND_GAP_FRAC * h)):
        return None
    if cut > BAND_CUT_CAP_FRAC * h:
        return None
    return cut


def edge_ink_flags(gray, l, t, r, b):
    """裁切框外一行/一列若仍有连续墨迹，返回被标记的边（可能切到内容）。"""
    flags = []
    span_x, span_y = r - l + 1, b - t + 1

    def longest(vals):
        best = cur = 0
        for v in vals:
            cur = cur + 1 if v else 0
            if cur > best:
                best = cur
        return best

    for name, row in (("top", t - 1), ("bottom", b + 1)):
        if 0 <= row < gray.shape[0]:
            line = gray[row, l : r + 1] < 235
            if line.mean() > EDGE_INK_LIMIT and longest(line) >= max(8, int(0.02 * span_x)):
                flags.append(name)
    for name, col in (("left", l - 1), ("right", r + 1)):
        if 0 <= col < gray.shape[1]:
            line = gray[t : b + 1, col] < 235
            if line.mean() > EDGE_INK_LIMIT and longest(line) >= max(8, int(0.02 * span_y)):
                flags.append(name)
    return flags


def detect_crop(data, pad_frac=0.012, trim_band=False):
    gray = np.asarray(Image.open(io.BytesIO(data)).convert("L")).astype(np.int16)
    h, w = gray.shape
    # Include isolated marks and headers. Skip trimming when the background is noisy.
    rows = np.flatnonzero((gray < 250).any(axis=1))
    if len(rows) == 0:
        return None
    t, b = int(rows[0]), int(rows[-1])
    if trim_band:
        tb = top_band_cut(gray)
        if tb is not None and tb > t:
            t = tb
    cols = np.flatnonzero((gray[t : b + 1] < 250).any(axis=0))
    if len(cols) == 0:
        return None
    l, r = int(cols[0]), int(cols[-1])
    py, px = max(5, int(pad_frac * h)), max(5, int(pad_frac * w))
    t, b = max(0, t - py), min(h - 1, b + py)
    l, r = max(0, l - px), min(w - 1, r + px)
    return dict(
        l=l,
        t=t,
        r=r,
        b=b,
        w=w,
        h=h,
        edge=edge_ink_flags(gray, l, t, r, b),
        src=dict(
            l=round(l / w * 100000),
            t=round(t / h * 100000),
            r=round((w - 1 - r) / w * 100000),
            b=round((h - 1 - b) / h * 100000),
        ),
    )


def run(text, bold=False, sup=False):
    rpr = "<w:rPr>" + (FONT_HINT if sup else FONT)
    if bold:
        rpr += "<w:b/><w:bCs/>"
    rpr += SZ
    if sup:
        rpr += '<w:vertAlign w:val="superscript"/>'
    return "<w:r>" + rpr + '</w:rPr><w:t xml:space="preserve">%s</w:t></w:r>' % escape(text)


def caption_p(e):
    """题注段落：编号（附加页含说明）加粗，实验本号与模态不加粗；核磁数字用真上标 run。"""
    ppr = '<w:pPr><w:ind w:right="142"/><w:jc w:val="center"/><w:rPr>' + FONT + SZ + "</w:rPr></w:pPr>"
    if "label" in e:
        s = run(e["label"], bold=True)
        if e["kind"] in SUP:
            isotope, suffix = SUP[e["kind"]]
            s += run(" ") + run(isotope, sup=True) + run(suffix)
        else:
            s += run(" " + ("Record" if e["kind"] == "记录" else MODTEXT[e["kind"]]))
        return "<w:p>" + ppr + s + "</w:p>"
    s = run(caption_iden(e), bold=True)
    if e["cls"] == "E":
        return "<w:p>" + ppr + s + run(" %s（实验本%s）" % (e["desc"], e["exp"])) + "</w:p>"
    if e["exp"]:
        s += run("（实验本%s）" % e["exp"])
    note = ("（%s）" % e["note"]) if e["note"] else ""
    if e["kind"] in SUP:
        n, rest = SUP[e["kind"]]
        s += run(" ") + run(n, sup=True) + run(rest + note)
    else:
        s += run(" " + MODTEXT[e["kind"]] + note)
    return "<w:p>" + ppr + s + "</w:p>"


def fit_size(cx, cy, max_emu=CY_MAX_EMU):
    """超高页自动降宽：保持纵横比，把图片高度压到 max_emu 以内。

    返回 (cx, cy, 是否降宽)。只有纵横比极大、按 14.7 cm 摆会溢出成两页的页会被降宽。
    """
    if cy <= max_emu:
        return cx, cy, False
    ncx = int(cx * max_emu / float(cy))
    ncy = int(round(ncx * cy / float(cx)))
    while ncy > max_emu and ncx > 1000:
        ncx -= 200
        ncy = int(round(ncx * cy / float(cx)))
    return ncx, ncy, True


def image_p(rid, cx, cy, pid, name, alt, src):
    rect = ""
    if src:
        rect = '<a:srcRect l="%d" t="%d" r="%d" b="%d"/>' % (src["l"], src["t"], src["r"], src["b"])
    return (
        '<w:p><w:pPr><w:ind w:right="142"/><w:jc w:val="left"/></w:pPr><w:r><w:drawing>'
        '<wp:inline distT="0" distB="0" distL="0" distR="0">'
        '<wp:extent cx="%d" cy="%d"/><wp:effectExtent l="0" t="0" r="0" b="0"/>'
        '<wp:docPr id="%d" name="Picture %d" descr="%s"/>'
        '<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/></wp:cNvGraphicFramePr>'
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic><pic:nvPicPr><pic:cNvPr id="0" name="%s"/><pic:cNvPicPr/></pic:nvPicPr>'
        '<pic:blipFill rotWithShape="1"><a:blip r:embed="%s"/>%s<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        '<pic:spPr bwMode="auto"><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:ln><a:noFill/></a:ln></pic:spPr>'
        "</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>"
    ) % (cx, cy, pid, pid, escape(alt, {'"': "&quot;"}), escape(name), rid, rect, cx, cy)


def load_source(path):
    if path.suffix.lower() == ".docx":
        pages, skipped = read_atlas_pages(path)
        if skipped:
            raise ValueError(f"Check unresolved input paragraphs/images: {skipped[:10]}")
        with zipfile.ZipFile(path) as z:
            for page in pages:
                page["data"] = z.read(page["media"])
        return pages
    items = json.loads(path.read_text(encoding="utf-8-sig"))
    pages = []
    for i, row in enumerate(items, 1):
        kind = row["kind"].replace(" NMR", "").replace("Record", "记录")
        if kind not in ORDER or not row["id"].strip():
            raise ValueError(f"Check id/kind at row {i}")
        src = (path.parent / row["image"]).resolve()
        if not src.is_relative_to(path.parent.resolve()) or Path(row["image"]).is_absolute():
            raise ValueError("Images must be relative paths below the manifest folder")
        pages.append(
            dict(
                cid=row["id"].strip(),
                kind=kind,
                data=src.read_bytes(),
                para=i,
                exp=row.get("sample", ""),
                note=row.get("note", ""),
                desc="",
                extra="",
                cls="D",
            )
        )
    return pages


def build(args):
    pages = load_source(args.source)
    if args.ids and len(set(args.ids)) != len(args.ids):
        raise ValueError("Duplicate compound selection")
    plan = build_plan(pages, args.start, args.ids)
    if not plan:
        raise ValueError("No pages selected")
    style = dict(
        font="Times New Roman",
        size=12,
        width_cm=14.7,
        label="{id}" if args.preset == "si" else "{id} {sample}",
    )
    if args.template:
        supplied = json.loads(args.template.read_text(encoding="utf-8-sig"))
        if set(supplied) - set(style):
            raise ValueError("Unknown template key")
        style.update(supplied)
    size, font = style["size"], style["font"]
    if not isinstance(size, int) or not 8 <= size <= 18 or not re.fullmatch(r"[\w .-]{1,64}", font):
        raise ValueError("Use a font name and 8–18 whole points")
    if "{id}" not in style["label"] or not 1 <= style["width_cm"] <= 14.7:
        raise ValueError("Include {id} and use a width of 1–14.7 cm")
    width = round(style["width_cm"] * 360000)
    body, rels, media, rows = [], [], {}, []
    for cid, entries in plan:
        for e in entries:
            if args.preset == "si" and e["kind"] == "记录":
                raise ValueError(
                    "Record pages require --preset archive. Provide a spectra-only manifest for SI."
                )
            n = len(rows) + 1
            data = e["data"]
            with Image.open(io.BytesIO(data)) as im:
                ext = {"JPEG": "jpg", "PNG": "png"}[im.format]
                w, h = im.size
                if im.getexif().get(274, 1) != 1 or getattr(im, "is_animated", False):
                    raise ValueError("Supply a single upright image")
                im.load()
            crop = None
            if args.trim and e["kind"] in CROP_KINDS:
                crop = detect_crop(data, trim_band=False)
            rect = crop["src"] if crop else None
            if crop:
                w, h = crop["r"] - crop["l"] + 1, crop["b"] - crop["t"] + 1
            cx, cy, capped = fit_size(width, round(width * h / w), 23 * 360000)
            member = f"image_{n:03}.{ext}"
            rid = f"rId{n}"
            rels.append(
                f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/{member}"/>'
            )
            media["word/media/" + member] = data
            label = style["label"].format(id=caption_iden(e), sample=e["exp"], page=n).strip()
            if e["cls"] == "E":
                label += " " + e["desc"]
            if e["note"]:
                label += " (" + e["note"] + ")"
            e["label"] = label
            paragraph = (
                caption_p(e)
                .replace(FONT, FONT.replace("Times New Roman", font))
                .replace(FONT_HINT, FONT_HINT.replace("Times New Roman", font))
                .replace(SZ, f'<w:sz w:val="{2 * size}"/>')
            )
            caption = "".join(
                x.text or "" for x in ET.fromstring(ROOT + paragraph + "</w:document>").iter(W + "t")
            )
            if rows:
                body.append(PAGEBREAK)
            body.extend([paragraph, image_p(rid, cx, cy, n, member, caption, rect)])
            rows.append(
                dict(
                    page=n,
                    cid=cid,
                    kind=e["kind"],
                    source_index=e["para"],
                    caption=caption,
                    media=member,
                    media_sha256=hashlib.sha256(data).hexdigest(),
                    cx=cx,
                    cy=cy,
                    capped=capped,
                    crop=rect,
                    edge_ink=crop["edge"] if crop else [],
                )
            )
    result = dict(
        preset=args.preset, style=style, compounds=[c for c, _ in plan], pages=len(rows), rows=rows
    )
    if args.plan:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    sect = (
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1440" w:bottom="1134" w:left="1701" w:right="1701" '
        'w:header="0" w:footer="0" w:gutter="0"/></w:sectPr>'
    )
    document = ROOT + "<w:body>" + "".join(body) + sect + "</w:body></w:document>"
    ET.fromstring(document)
    ns = "http://schemas.openxmlformats.org"

    def relationships(content):
        return f'<Relationships xmlns="{ns}/package/2006/relationships">{content}</Relationships>'

    args.out.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(args.out / "atlas.docx", "x", zipfile.ZIP_DEFLATED) as z:
        z.writestr(
            "[Content_Types].xml",
            f'<Types xmlns="{ns}/package/2006/content-types">'
            '<Default Extension="jpg" ContentType="image/jpeg"/>'
            '<Default Extension="png" ContentType="image/png"/>'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        )
        z.writestr(
            "_rels/.rels",
            relationships(
                f'<Relationship Id="rId1" Type="{ns}/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            ),
        )
        z.writestr("word/document.xml", document)
        z.writestr("word/_rels/document.xml.rels", relationships("".join(rels)))
        for name, data in media.items():
            z.writestr(name, data)
    (args.out / "plan.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Created atlas.docx and plan.json ({len(rows)} pages)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, default=Path("atlas-output"))
    parser.add_argument("--ids", nargs="+")
    parser.add_argument("--start")
    parser.add_argument("--preset", choices=["si", "archive"], default="si")
    parser.add_argument("--template", type=Path)
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--trim", action="store_true", help="Trim whitespace on records and HRMS only")
    build(parser.parse_args())
