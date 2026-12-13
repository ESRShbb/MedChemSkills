import argparse
import hashlib
import io
import json
import os
import sys
import zipfile
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image, ImageDraw

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"

EMU_PER_CM = 360000
DISP_W_CM = 14.7
DISP_W_TOL_CM = 0.05
CX_14P7 = int(round(DISP_W_CM * EMU_PER_CM))
LEFT_MIN_CM = 2.9
RIGHT_MAX_CM = 18.1
BOTTOM_MAX_CM = 28.8
CAP_TOP_MAX_CM = 5.0
CAP_H_MAX_CM = 1.2
MIN_DPI = 300
MIN_EFF_DPI = 250
IND_RIGHT = "142"
SZ_VAL = "24"
WEST_FONT = "Times New Roman"
EAST_FONT = "宋体"
SUP_TEXTS = ("1", "13", "19")
UNICODE_SUP = "\u00b9\u00b2\u00b3\u2070\u2074\u2075\u2076\u2077\u2078\u2079"
INK_THRESHOLD = 225
# 裁切边界墨迹：> 2% 即列为「边界可疑页」进待目视清单；> 6% 且连续段够长才算切到内容、直接判不过
EDGE_INK_LIMIT = 0.02
EDGE_INK_MIN_RUN = 0.02
EDGE_INK_FAIL = 0.06
EDGE_INK_FAIL_RUN = 0.05
BLANK_INK_LIMIT = 0.002
MAX_PRINTED_FAILURES = 12


def classify_para(p):
    """返回 (类型, 文字, 是否含图)。"""
    text = "".join(t.text or "" for t in p.iter(W + "t"))
    has_drawing = p.find(".//" + W + "drawing") is not None
    has_break = any(b.get(W + "type") == "page" for b in p.iter(W + "br"))
    has_other = p.find(".//" + W + "tbl") is not None or p.find(".//" + W + "object") is not None
    if has_other:
        return "other", text, has_drawing
    if has_drawing and not text:
        return "image", text, has_drawing
    if has_break and not text and not has_drawing:
        return "break", text, has_drawing
    if not text and not has_drawing:
        return "empty", text, has_drawing
    return "caption", text, has_drawing


def check_caption(p, style=None):
    style = style or {}
    WEST_FONT = style.get("font", "Times New Roman")
    SZ_VAL = str(style.get("size", 12) * 2)
    """题注段落 run 级检查。"""
    issues = []
    ppr = p.find(W + "pPr")
    jc = ppr.find(W + "jc") if ppr is not None else None
    if jc is None or jc.get(W + "val") != "center":
        issues.append("题注未居中")
    ind = ppr.find(W + "ind") if ppr is not None else None
    if ind is None or ind.get(W + "right") != IND_RIGHT:
        issues.append("题注右缩进不是 142 twips")
    runs = [c for c in p if c.tag == W + "r"]
    if not runs:
        issues.append("题注没有 run")
    sup = []
    for r in runs:
        rpr = r.find(W + "rPr")
        fonts = rpr.find(W + "rFonts") if rpr is not None else None
        if fonts is None:
            issues.append("run 缺 rFonts")
            continue
        if fonts.get(W + "ascii") != WEST_FONT:
            issues.append("西文字体与模板不一致: %r" % fonts.get(W + "ascii"))
        if fonts.get(W + "eastAsia") != EAST_FONT:
            issues.append("中文字体不是宋体: %r" % fonts.get(W + "eastAsia"))
        sz = rpr.find(W + "sz")
        if sz is None or sz.get(W + "val") != SZ_VAL:
            issues.append("字号与模板不一致: %r" % (sz.get(W + "val") if sz is not None else None))
        va = rpr.find(W + "vertAlign")
        if va is not None and va.get(W + "val") == "superscript":
            sup.append("".join(t.text or "" for t in r.iter(W + "t")))
    text = "".join(t.text or "" for t in p.iter(W + "t"))
    for s in sup:
        if s not in SUP_TEXTS:
            issues.append("上标 run 内容异常: %r" % s)
    if text.count("NMR") and len(sup) != 1:
        issues.append("核磁题注上标 run 数为 %d" % len(sup))
    if not text.count("NMR") and sup:
        issues.append("非核磁题注出现上标 run")
    bad = [c for c in text if c in UNICODE_SUP]
    if bad:
        issues.append("题注含 Unicode 上标字符: %r" % "".join(bad))
    return issues


def longest_run(vals):
    best = cur = 0
    for v in vals:
        cur = cur + 1 if v else 0
        if cur > best:
            best = cur
    return best


def crop_edge_ink(gray, crop):
    """按 a:srcRect 反算裁切框，量框外一行/一列的墨迹占比与最长连续段。"""
    h, w = gray.shape
    l = int(round(crop[0] * w))
    t = int(round(crop[1] * h))
    r = w - 1 - int(round(crop[2] * w))
    b = h - 1 - int(round(crop[3] * h))
    span_x, span_y = r - l + 1, b - t + 1
    out = []
    for name, row in (("top", t - 1), ("bottom", b + 1)):
        if 0 <= row < h:
            line = gray[row, l : r + 1] < INK_THRESHOLD
            out.append(
                dict(
                    edge=name,
                    coverage=round(float(line.mean()), 4),
                    run=round(longest_run(line) / float(span_x), 4),
                )
            )
    for name, col in (("left", l - 1), ("right", r + 1)):
        if 0 <= col < w:
            line = gray[t : b + 1, col] < INK_THRESHOLD
            out.append(
                dict(
                    edge=name,
                    coverage=round(float(line.mean()), 4),
                    run=round(longest_run(line) / float(span_y), 4),
                )
            )
    return out


def check_images(z, doc, rels, plan_digests=None, plan_widths=None, plan_shared=None):
    """图片可解析、显示宽度、有效 dpi、纵横比、重复与裁切边界墨迹。"""
    issues = []
    rows = []
    digests = {}
    pages_of = {}
    blanks = {}
    edges = []
    cut = []
    capped = []
    for page, d in enumerate(doc.iter(W + "drawing"), start=1):
        ext = d.find(".//" + WP + "extent")
        blip = d.find(".//" + A + "blip")
        src = d.find(".//" + A + "srcRect")
        if blip is None:
            issues.append("drawing 内没有 a:blip")
            continue
        target = rels.get(blip.get(R + "embed"))
        if not target:
            issues.append("a:blip 没有对应关系项")
            continue
        part = "word/" + target.lstrip("/")
        try:
            data = z.read(part)
        except KeyError:
            issues.append("关系项指向的图片不存在: %s" % part)
            continue
        digest = hashlib.sha256(data).hexdigest()
        digests.setdefault(digest, []).append(part)
        pages_of.setdefault(digest, []).append(page)
        if plan_digests is not None:
            want = plan_digests.get(page)
            if want is not None and want != digest:
                issues.append("第 %d 页图片与计划不一致: %s" % (page, part))
        try:
            with Image.open(io.BytesIO(data)) as im:
                px_w, px_h = im.size
                small = im.convert("L")
                small.thumbnail((400, 400))
                grey = np.asarray(small)
        except Exception as exc:
            issues.append("图片无法解析: %s (%s)" % (part, exc))
            continue
        blanks[digest] = float((grey < INK_THRESHOLD).mean()) < BLANK_INK_LIMIT
        if ext is None:
            issues.append("drawing 缺 wp:extent: %s" % part)
            continue
        cx, cy = int(ext.get("cx")), int(ext.get("cy"))
        disp_w = cx / EMU_PER_CM
        want_cx = (plan_widths or {}).get(page)
        if want_cx:
            if abs(cx - want_cx) > 4000:
                issues.append("第 %d 页显示宽度 %d EMU 与计划 %d 不一致" % (page, cx, want_cx))
            elif want_cx < CX_14P7:
                capped.append(dict(page=page, cx_cm=round(disp_w, 2)))
        elif abs(disp_w - DISP_W_CM) > DISP_W_TOL_CM:
            issues.append("显示宽度 %.2f cm 不是 14.7 cm: %s" % (disp_w, part))
        crop = [0.0, 0.0, 0.0, 0.0]
        if src is not None:
            crop = [int(src.get(k) or 0) / 100000.0 for k in ("l", "t", "r", "b")]
            if sum(crop) >= 1:
                issues.append("裁剪比例越界: %s" % part)
        crop_w = px_w * (1 - crop[0] - crop[2])
        crop_h = px_h * (1 - crop[1] - crop[3])
        if crop_w <= 0 or crop_h <= 0:
            issues.append("裁剪后无剩余画幅: %s" % part)
            continue
        inches = disp_w / 2.54
        src_dpi = px_w / inches
        eff_dpi = crop_w / inches
        if src_dpi < MIN_DPI:
            issues.append("图源分辨率 %.0f dpi 低于 300: %s" % (src_dpi, part))
        if eff_dpi < MIN_EFF_DPI:
            issues.append("裁切后有效分辨率 %.0f dpi 低于 250: %s" % (eff_dpi, part))
        if abs(crop_h / crop_w - cy / cx) > 0.02:
            issues.append("显示纵横比与图片不一致: %s" % part)
        if src is not None:
            with Image.open(io.BytesIO(data)) as im:
                grey_full = np.asarray(im.convert("L")).astype(np.int16)
            hit = crop_edge_ink(grey_full, crop)
            suspect = [e for e in hit if e["coverage"] > EDGE_INK_LIMIT and e["run"] >= EDGE_INK_MIN_RUN]
            hard = [e for e in hit if e["coverage"] > EDGE_INK_FAIL and e["run"] >= EDGE_INK_FAIL_RUN]
            if suspect:
                edges.append(
                    dict(page=page, part=part, edges=[e["edge"] for e in suspect], detail=suspect)
                )
            if hard:
                cut.append(dict(page=page, part=part, edges=[e["edge"] for e in hard], detail=hard))
        rows.append(
            dict(
                page=page,
                part=part,
                px="%dx%d" % (px_w, px_h),
                disp_w_cm=round(disp_w, 3),
                src_dpi=round(src_dpi, 1),
                eff_dpi=round(eff_dpi, 1),
                crop=[round(v * 100, 1) for v in crop],
            )
        )
    shared_placeholder = []
    placeholder_pages = []
    inherited_dup = []
    for digest, parts in digests.items():
        if blanks.get(digest):
            if len(parts) > 1:
                shared_placeholder.append(parts[0])
            issues.append("Check blank or nearly blank page(s): %s" % pages_of[digest])
            placeholder_pages.extend(pages_of.get(digest, []))
            continue
        if len(parts) <= 1:
            continue
        if digest in (plan_shared or ()):
            # 合册本身就把同一张图挂在两页上（同一实验本号两套编号、核磁页共用扫描件等）
            inherited_dup.append(dict(pages=sorted(pages_of.get(digest, [])), parts=parts))
            continue
        issues.append("完全重复的图片: %s" % ", ".join(parts))
    for e in cut:
        issues.append(
            "裁切边界: 第 %d 页 %s 边可能切到内容 (%s)" % (e["page"], "/".join(e["edges"]), e["part"])
        )
    return dict(
        issues=issues,
        rows=rows,
        edges=edges,
        cut=cut,
        capped=capped,
        shared_placeholder=sorted(shared_placeholder),
        placeholder_pages=sorted(placeholder_pages),
        inherited_duplicates=inherited_dup,
    )


def check_plan(plan, captions):
    """题注文字逐页比对 + 页序与合册顺序一致性。"""
    issues = []
    rows = plan.get("rows") or []
    if len(rows) != len(captions):
        issues.append("计划页数 %d 与文档题注数 %d 不一致" % (len(rows), len(captions)))
    for i, (row, text) in enumerate(zip(rows, captions), start=1):
        if row.get("caption") != text:
            issues.append("第 %d 页题注与计划不一致: 文档 %r / 计划 %r" % (i, text, row.get("caption")))
    order, seen = [], set()
    for row in rows:
        cid = row.get("cid")
        if not order or order[-1] != cid:
            if cid in seen:
                issues.append("化合物 %s 的页在文档里不连续" % cid)
            order.append(cid)
            seen.add(cid)
    prev, prev_page = None, None
    for i, row in enumerate(rows, start=1):
        if row.get("desc"):
            continue
        para = row.get("hece_para")
        if prev is not None and para is not None and para <= prev:
            issues.append(
                "第 %d 页与合册顺序不一致（段落 %s 不大于第 %d 页的 %s）" % (i, para, prev_page, prev)
            )
        prev, prev_page = para, i
    first_main = {}
    for i, row in enumerate(rows, start=1):
        if not row.get("desc"):
            first_main.setdefault(row.get("cid"), i)
    for i, row in enumerate(rows, start=1):
        if row.get("desc"):
            first = first_main.get(row.get("cid"))
            if first is None:
                issues.append("第 %d 页附加页 %s 在文档里没有对应化合物页" % (i, row.get("cid")))
            elif i > first:
                issues.append(
                    "第 %d 页附加页没排在本化合物原始实验记录之前: %s %s"
                    % (i, row.get("cid"), row.get("desc"))
                )
    span = {}
    for row in rows:
        para = row.get("hece_para")
        cid = row.get("cid")
        if para is None:
            continue
        span[cid] = min(span.get(cid, para), para)
    seq = [span[c] for c in order if c in span]
    for a, b, cid in zip(seq, seq[1:], order[1:]):
        if b <= a:
            issues.append("化合物 %s 的合册首见位置 %s 未晚于上一个化合物 %s" % (cid, b, a))
    return issues


def render_pages(pdf_path, scale, sheets_dir, placeholder_pages=()):
    """逐页渲染并量版面边界; 顺带出缩略预览。"""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return None, ["未安装 pypdfium2, 跳过逐页版面检查"]
    if sheets_dir:
        os.makedirs(sheets_dir, exist_ok=True)
    pdf = pdfium.PdfDocument(pdf_path)
    n = len(pdf)
    issues = []
    metrics = []
    shots = []
    sheet_first = 1
    placeholder_pages = set(placeholder_pages or ())

    def add_shot(raw, page_no):
        nonlocal sheet_first
        if not sheets_dir:
            return
        thumb = raw.copy()
        thumb.thumbnail((180, 254))
        if not shots:
            sheet_first = page_no
        shots.append(thumb)
        if len(shots) == 84:
            write_sheet(shots, sheets_dir, sheet_first)
            shots.clear()

    for i in range(n):
        page = pdf[i]
        w_pt, h_pt = page.get_size()
        raw = page.render(scale=scale).to_pil().convert("RGB")
        arr = np.asarray(raw.convert("L"))
        px_per_cm = arr.shape[1] / (w_pt / 72.0 * 2.54)
        ink = arr < INK_THRESHOLD
        rows = np.where(ink.sum(axis=1) >= 3)[0]
        if len(rows) == 0:
            issues.append("第 %d 页整页无墨迹" % (i + 1))
            metrics.append(dict(page=i + 1, blank=True))
            continue
        groups = []
        s = prev = int(rows[0])
        for v in rows[1:]:
            v = int(v)
            if v - prev <= 5:
                prev = v
            else:
                groups.append((s, prev))
                s = prev = v
        groups.append((s, prev))
        if (i + 1) in placeholder_pages:
            # 待补空白占位页：只有题注、没有图，属预期
            metrics.append(
                dict(page=i + 1, placeholder=True, cap_top_cm=round(groups[0][0] / px_per_cm, 2))
            )
            add_shot(raw, i + 1)
            if (i + 1) % 50 == 0:
                print("  已渲染 %d / %d 页" % (i + 1, n), flush=True)
            continue
        cap_h = groups[0][1] - groups[0][0] + 1
        cap_top = None
        if len(groups) >= 2 and cap_h < CAP_H_MAX_CM * px_per_cm:
            cap_top = groups[0][0] / px_per_cm
            img_top = groups[1][0]
            if cap_h < 3:
                issues.append("第 %d 页题注区没有文字" % (i + 1))
            if cap_top > CAP_TOP_MAX_CM:
                issues.append("第 %d 页题注不在页面上部 (%.2f cm)" % (i + 1, cap_top))
        else:
            issues.append("第 %d 页题注与图未分离或题注缺失" % (i + 1))
            img_top = groups[0][0]
        sub = ink[img_top:]
        cols = np.where(sub.sum(axis=0) >= 3)[0]
        sub_rows = np.where(sub.sum(axis=1) >= 3)[0]
        if len(cols) == 0 or len(sub_rows) == 0:
            issues.append("第 %d 页图片区无墨迹" % (i + 1))
            metrics.append(dict(page=i + 1, blank=True))
            continue
        left_cm = cols[0] / px_per_cm
        right_cm = cols[-1] / px_per_cm
        bottom_cm = (img_top + int(sub_rows[-1])) / px_per_cm
        if left_cm < LEFT_MIN_CM:
            issues.append("第 %d 页左边界 %.2f cm 越界" % (i + 1, left_cm))
        if right_cm > RIGHT_MAX_CM:
            issues.append("第 %d 页右边界 %.2f cm 越界" % (i + 1, right_cm))
        if bottom_cm > BOTTOM_MAX_CM:
            issues.append("第 %d 页底部 %.2f cm 越界" % (i + 1, bottom_cm))
        metrics.append(
            dict(
                page=i + 1,
                left_cm=round(left_cm, 2),
                right_cm=round(right_cm, 2),
                bottom_cm=round(bottom_cm, 2),
                cap_top_cm=None if cap_top is None else round(cap_top, 2),
            )
        )
        add_shot(raw, i + 1)
        if (i + 1) % 50 == 0:
            print("  已渲染 %d / %d 页" % (i + 1, n), flush=True)
    if sheets_dir and shots:
        write_sheet(shots, sheets_dir, n - len(shots) + 1)
    return dict(pages=n, metrics=metrics), issues


def write_sheet(shots, sheets_dir, first_page):
    cols, cell_w, pad = 12, 180, 6
    cell_h = int(cell_w * 1.414)
    rows = (len(shots) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (cell_w + pad) + pad, rows * (cell_h + pad) + pad), "white")
    draw = ImageDraw.Draw(sheet)
    for j, im in enumerate(shots):
        r, c = divmod(j, cols)
        x0 = pad + c * (cell_w + pad)
        y0 = pad + r * (cell_h + pad)
        draw.rectangle([x0, y0, x0 + cell_w, y0 + cell_h], outline=(200, 200, 200))
        sheet.paste(im, (x0 + (cell_w - im.width) // 2, y0 + (cell_h - im.height) // 2))
        draw.text((x0 + 3, y0 + 2), str(first_page + j), fill=(200, 0, 0))
    sheet.save(os.path.join(sheets_dir, "预览-%03d-%03d.png" % (first_page, first_page + len(shots) - 1)))


def analyze(docx_path, pdf_path=None, sheets_dir=None, expect_pages=None, scale=1.2, plan_path=None):
    failures = []
    report = dict(
        docx=os.path.basename(docx_path),
        pdf=os.path.basename(pdf_path) if pdf_path else None,
        plan=os.path.basename(plan_path) if plan_path else None,
    )
    style = {}
    if plan_path:
        with open(plan_path, encoding="utf-8") as stream:
            style = json.load(stream).get("style", {})
    z = zipfile.ZipFile(docx_path)
    doc = ET.fromstring(z.read("word/document.xml"))
    rels = {}
    for rel in ET.fromstring(z.read("word/_rels/document.xml.rels")):
        rels[rel.get("Id")] = rel.get("Target")
    body = doc.find(W + "body")
    paras = [c for c in body if c.tag == W + "p"]
    extra = [c.tag for c in body if c.tag not in (W + "p", W + "sectPr")]
    kinds, captions, cap_texts = [], [], []
    for p in paras:
        kind, text, _ = classify_para(p)
        kinds.append(kind)
        if kind == "caption":
            captions.append(p)
            cap_texts.append(text)
    n_img = kinds.count("image")
    n_cap = kinds.count("caption")
    n_break = kinds.count("break")
    n_empty = kinds.count("empty")
    n_other = kinds.count("other") + len(extra)
    expected = []
    for i in range(n_cap):
        expected.append("caption")
        expected.append("image")
        if i != n_cap - 1:
            expected.append("break")
    if n_empty:
        failures.append("存在 %d 个空段" % n_empty)
    if n_other:
        failures.append("存在 %d 个表格、对象或非题注段" % n_other)
    if kinds != expected:
        failures.append("段落结构不是「题注/图片/分页符」逐页交替")
    if n_img != n_cap:
        failures.append("图段数 %d 与题注数 %d 不一致" % (n_img, n_cap))
    if n_break != n_img - 1:
        failures.append("分页符 %d 个, 页数 %d 时应有 %d 个" % (n_break, n_img, n_img - 1))
    pages = n_img
    if expect_pages is not None and pages != expect_pages:
        failures.append("结构页数 %d 与预期 %d 不一致" % (pages, expect_pages))
    report["structure"] = dict(
        pages=pages, images=n_img, captions=n_cap, pagebreaks=n_break, empty=n_empty, other=n_other
    )
    caption_failures = {}
    for i, p in enumerate(captions):
        iss = check_caption(p, style)
        if iss:
            caption_failures[i + 1] = iss
            for m in iss:
                failures.append("第 %d 页题注: %s" % (i + 1, m))
    report["captions"] = dict(
        total=n_cap, custom_issues=len(caption_failures), first_pages=sorted(caption_failures)[:20]
    )
    plan_digests = None
    plan_widths = None
    plan_shared = None
    if plan_path:
        with io.open(plan_path, encoding="utf-8") as fh:
            plan = json.load(fh)
        plan_issues = check_plan(plan, cap_texts)
        failures.extend("计划: " + m for m in plan_issues)
        report["plan_check"] = dict(
            pages=len(plan.get("rows") or []),
            issues=plan_issues,
            compounds=len(plan.get("compounds") or []),
        )
        plan_digests = {
            r["page"]: r.get("media_sha256") for r in plan.get("rows") or [] if r.get("media_sha256")
        }
        plan_widths = {r["page"]: r.get("cx") for r in plan.get("rows") or [] if r.get("cx")}
        groups = {}
        for r in plan.get("rows") or []:
            if r.get("media_sha256"):
                groups.setdefault(r["media_sha256"], []).append(r.get("page"))
        plan_shared = {d for d, ps in groups.items() if len(ps) > 1}
    imgs = check_images(z, doc, rels, plan_digests, plan_widths, plan_shared)
    img_issues, img_rows = imgs["issues"], imgs["rows"]
    edge_rows, cut_rows, capped_rows = imgs["edges"], imgs["cut"], imgs["capped"]
    if style.get("width_cm"):
        capped_rows = [r for r in capped_rows if r["cx_cm"] < style["width_cm"] - 0.01]
    failures.extend("图片: " + m for m in img_issues)
    report["images"] = dict(
        total=len(img_rows),
        min_src_dpi=min([r["src_dpi"] for r in img_rows], default=None),
        min_eff_dpi=min([r["eff_dpi"] for r in img_rows], default=None),
        issues=img_issues,
    )
    report["crop_edges"] = dict(
        suspect=len(edge_rows), pages=edge_rows, cut=len(cut_rows), cut_pages=cut_rows
    )
    report["shared_placeholder"] = imgs["shared_placeholder"]
    report["placeholder_pages"] = imgs["placeholder_pages"]
    inherited = imgs["inherited_duplicates"]
    by_page = {r.get("page"): r for r in (plan.get("rows") or [])} if plan_path else {}
    labels = [
        ["第 %d 页 %s" % (p, by_page.get(p, {}).get("caption") or "?") for p in g["pages"]]
        for g in inherited
    ]
    report["duplicates"] = dict(inherited=inherited, labels=labels)
    report["capped"] = dict(
        count=len(capped_rows), pages=capped_rows, planned=(plan.get("capped") or []) if plan_path else []
    )
    if pdf_path:
        rendered, render_issues = render_pages(pdf_path, scale, sheets_dir, imgs["placeholder_pages"])
        if rendered is None:
            failures.extend(render_issues)
            report["render"] = dict(skipped=True, issues=render_issues)
        else:
            report["render"] = dict(pages=rendered["pages"], metrics=rendered["metrics"])
            failures.extend(render_issues)
            pdf_pages = rendered["pages"]
            if pdf_pages != pages:
                failures.append("PDF 实际页数 %d 与结构页数 %d 不一致" % (pdf_pages, pages))
    report["failures"] = failures
    z.close()
    report["passed"] = not failures
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description="逐页谱图册 DOCX 复核")
    ap.add_argument("docx")
    ap.add_argument("--pdf", help="由本任务 Word 会话导出的 PDF; 给了才做逐页版面检查")
    ap.add_argument("--sheets", help="缩略预览输出目录")
    ap.add_argument("--plan", help="build_atlas.py 生成的 caption_plan.json; 给了才比对题注与页序")
    ap.add_argument("--expect-pages", type=int, dest="expect_pages", help="预期页数")
    ap.add_argument("--scale", type=float, default=1.2, help="渲染倍率, 默认 1.2")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    report = analyze(args.docx, args.pdf, args.sheets, args.expect_pages, args.scale, args.plan)
    out = os.path.splitext(args.docx)[0] + ".qc.json"
    with io.open(out, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    st = report["structure"]
    print("文档: %s" % args.docx)
    print(
        "结构: 页数 %d / 图 %d / 题注 %d / 分页符 %d / 空段 %d"
        % (st["pages"], st["images"], st["captions"], st["pagebreaks"], st["empty"])
    )
    print(
        "题注: %d 条, 有问题的页 %d" % (report["captions"]["total"], report["captions"]["custom_issues"])
    )
    if "plan_check" in report:
        print(
            "计划: %d 页 / %d 化合物, 问题 %d"
            % (
                report["plan_check"]["pages"],
                report["plan_check"]["compounds"],
                len(report["plan_check"]["issues"]),
            )
        )
    print(
        "图片: %d 张, 图源最低 %s dpi, 裁切后最低 %s dpi"
        % (report["images"]["total"], report["images"]["min_src_dpi"], report["images"]["min_eff_dpi"])
    )
    print(
        "裁切边界: 待目视可疑 %d 页, 判为切到内容 %d 页"
        % (report["crop_edges"]["suspect"], report["crop_edges"]["cut"])
    )
    if report["shared_placeholder"]:
        print("共用空白占位图（待补页，豁免重复判定）: %s" % ", ".join(report["shared_placeholder"]))
    if report["placeholder_pages"]:
        print(
            "空白占位待补页（只有题注）: %s"
            % ", ".join("第 %d 页" % p for p in report["placeholder_pages"])
        )
    if report["duplicates"]["labels"]:
        print("合册本身就重复的图 %d 组（沿用合册，不计复核失败）:" % len(report["duplicates"]["labels"]))
        for group in report["duplicates"]["labels"]:
            print("    " + " || ".join(group))
    if report["capped"]["count"]:
        print(
            "超高自动降宽: %d 页 %s"
            % (
                report["capped"]["count"],
                ", ".join(
                    "第 %d 页 %.2f cm" % (r["page"], r["cx_cm"]) for r in report["capped"]["pages"]
                ),
            )
        )
    if "render" in report and not report["render"].get("skipped"):
        print("版面: 逐页渲染 %d 页" % report["render"]["pages"])
    print("报告: %s" % out)
    if report["passed"]:
        print("Requested checks passed. Review flags and confirm image identity.")
        return 0
    print("复核未通过: %d 条" % len(report["failures"]))
    for m in report["failures"][:MAX_PRINTED_FAILURES]:
        print("  - %s" % m)
    if len(report["failures"]) > MAX_PRINTED_FAILURES:
        print("  ...另有 %d 条, 见报告" % (len(report["failures"]) - MAX_PRINTED_FAILURES))
    return 1


if __name__ == "__main__":
    sys.exit(main())
