# -*- coding: utf-8 -*-
"""qc_atlas.py 的最小负向门。

合成一份结构正确的 2 页谱图册, 确认能通过; 再逐项破坏单一条件,
确认每一项都必须被判定为不通过。不依赖 Word 与 PDF, 只查结构、题注、计划与图片。
"""

import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import qc_atlas

W = qc_atlas.W
FONT = '<w:rFonts w:ascii="%s" w:eastAsia="宋体" w:hAnsi="%s"/>'
SZ = '<w:sz w:val="24"/><w:szCs w:val="28"/>'
CX = 5292000


def png_bytes(px_w, px_h, band=None, dash=None):
    arr = np.full((px_h, px_w, 3), 255, dtype=np.uint8)
    arr[20 : px_h - 20, 20:40] = 0
    arr[20:40, 20 : px_w - 20] = 0
    if band:
        y0, y1 = band
        arr[y0:y1, :] = 0
    if dash:
        y0, y1, x0, x1 = dash
        arr[y0:y1, x0:x1] = 0
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return buf.getvalue()


def blank_png_bytes(px_w, px_h):
    buf = io.BytesIO()
    Image.fromarray(np.full((px_h, px_w, 3), 255, dtype=np.uint8)).save(buf, format="PNG")
    return buf.getvalue()


def caption_xml(ascii_font="Times New Roman", sup_text="1", tail="H NMR", sup=True, text=None):
    font = FONT % (ascii_font, ascii_font)
    out = (
        '<w:p><w:pPr><w:ind w:right="142"/><w:jc w:val="center"/><w:rPr>' + font + SZ + "</w:rPr></w:pPr>"
    )
    if text is not None:
        return (
            out
            + "<w:r><w:rPr>"
            + font
            + SZ
            + '</w:rPr><w:t xml:space="preserve">'
            + text
            + "</w:t></w:r></w:p>"
        )
    out += (
        "<w:r><w:rPr>"
        + font
        + "<w:b/><w:bCs/>"
        + SZ
        + '</w:rPr><w:t xml:space="preserve">TestA</w:t></w:r>'
    )
    out += "<w:r><w:rPr>" + font + SZ + '</w:rPr><w:t xml:space="preserve">（实验本MOCK001）</w:t></w:r>'
    out += "<w:r><w:rPr>" + font + SZ + '</w:rPr><w:t xml:space="preserve"> </w:t></w:r>'
    if sup:
        out += (
            "<w:r><w:rPr>"
            + font
            + SZ
            + '<w:vertAlign w:val="superscript"/></w:rPr><w:t>'
            + sup_text
            + "</w:t></w:r>"
        )
    out += "<w:r><w:rPr>" + font + SZ + '</w:rPr><w:t xml:space="preserve">' + tail + "</w:t></w:r>"
    return out + "</w:p>"


def image_xml(rid, pid, cx=CX, cy=5292000, src=None):
    rect = ""
    if src:
        rect = '<a:srcRect l="%d" t="%d" r="%d" b="%d"/>' % src
    return (
        '<w:p><w:pPr><w:ind w:right="142"/><w:jc w:val="left"/></w:pPr><w:r><w:drawing>'
        '<wp:inline><wp:extent cx="%d" cy="%d"/>'
        '<wp:docPr id="%d" name="Picture %d"/>'
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic><pic:nvPicPr><pic:cNvPr id="0" name="i%d"/><pic:cNvPicPr/></pic:nvPicPr>'
        '<pic:blipFill><a:blip r:embed="%s"/>%s<a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
        "</a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>"
        % (cx, cy, pid, pid, pid, rid, rect, cx, cy)
    )


BREAK = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
NS = (
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"'
)
SECT = '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/></w:sectPr>'
CT = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="png" ContentType="image/png"/>'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    "</Types>"
)
PKG_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
    "</Relationships>"
)


def build(
    path,
    ascii_font="Times New Roman",
    sup_text="1",
    tail="H NMR",
    sup=True,
    px=(1800, 2250),
    cx=CX,
    duplicate=False,
    with_break=True,
    extra_empty=False,
    caption_text=None,
    src=None,
    band=None,
    dash=None,
    blank_duplicate=False,
):
    cy = int(cx * px[1] / px[0])
    if src:
        crop_h = px[1] * (1 - src[1] / 100000.0 - src[3] / 100000.0)
        crop_w = px[0] * (1 - src[0] / 100000.0 - src[2] / 100000.0)
        cy = int(round(cx * crop_h / crop_w))
    parts = []
    for i in (1, 2):
        parts.append(caption_xml(ascii_font, sup_text, tail, sup, caption_text))
        parts.append(image_xml("rId%d" % i, i, cx, cy, src))
        if i == 1 and with_break:
            parts.append(BREAK)
    if extra_empty:
        parts.insert(0, "<w:p/>")
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document ' + NS + ">"
        "<w:body>" + "".join(parts) + SECT + "</w:body></w:document>"
    )
    target2 = "media/image_001.png" if (duplicate or blank_duplicate) else "media/image_002.png"
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image_001.png"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="%s"/>'
        "</Relationships>" % target2
    )
    blob = blank_png_bytes(*px) if blank_duplicate else png_bytes(*px, band=band, dash=dash)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zo:
        zo.writestr("[Content_Types].xml", CT)
        zo.writestr("_rels/.rels", PKG_RELS)
        zo.writestr("word/document.xml", document)
        zo.writestr("word/_rels/document.xml.rels", rels)
        zo.writestr("word/media/image_001.png", blob)
        if not duplicate and not blank_duplicate:
            zo.writestr("word/media/image_002.png", png_bytes(px[0], px[1] + 6))
    return blob


class QcAtlasTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="qc_atlas_")
        self.path = os.path.join(self.tmp, "a.docx")

    def check(self, plan_path=None, **kw):
        build(self.path, **kw)
        return qc_atlas.analyze(self.path, plan_path=plan_path)

    def assert_fails(self, needle, **kw):
        rep = self.check(**kw)
        self.assertFalse(rep["passed"], "本应不通过: %s" % needle)
        self.assertTrue(
            any(needle in f for f in rep["failures"]), "未命中 %s: %s" % (needle, rep["failures"])
        )

    def test_pass(self):
        rep = self.check()
        self.assertTrue(rep["passed"], rep["failures"])
        self.assertEqual(
            rep["structure"], dict(pages=2, images=2, captions=2, pagebreaks=1, empty=0, other=0)
        )

    def test_west_font(self):
        self.assert_fails("西文字体", ascii_font="Arial")

    def test_sup_text(self):
        self.assert_fails("上标 run 内容异常", sup_text="2")

    def test_unicode_sup(self):
        self.assert_fails("Unicode 上标字符", tail="¹H NMR", sup=False)

    def test_pagebreak(self):
        self.assert_fails("分页符", with_break=False)

    def test_empty_paragraph(self):
        self.assert_fails("空段", extra_empty=True)

    def test_duplicate_image(self):
        self.assert_fails("完全重复的图片", duplicate=True)

    def test_low_dpi(self):
        self.assert_fails("低于 300", px=(600, 750))

    def test_display_width(self):
        self.assert_fails("显示宽度", cx=4800000)

    def test_expect_pages_mismatch(self):
        build(self.path)
        rep = qc_atlas.analyze(self.path, expect_pages=3)
        self.assertTrue(any("与预期 3 不一致" in f for f in rep["failures"]), rep["failures"])

    def write_plan(self, rows):
        path = os.path.join(self.tmp, "plan.json")
        with io.open(path, "w", encoding="utf-8") as fh:
            json.dump(dict(rows=rows, compounds=["TestA"], pages=len(rows)), fh, ensure_ascii=False)
        return path

    def test_caption_plan_mismatch(self):
        """无实验本号题注：文档题注少了「实验本」，逐页比对必须报出不一致。"""
        build(self.path, caption_text="MockCloud（实验本MOCK000） 原始实验记录")
        plan = self.write_plan(
            [
                dict(
                    page=1,
                    cid="MockCloud",
                    desc="",
                    exp="",
                    kind="记录",
                    note="",
                    caption="MockCloud 原始实验记录",
                    hece_para=10,
                ),
                dict(
                    page=2,
                    cid="MockCloud",
                    desc="",
                    exp="",
                    kind="记录",
                    note="",
                    caption="MockCloud 原始实验记录",
                    hece_para=12,
                ),
            ]
        )
        rep = qc_atlas.analyze(self.path, plan_path=plan)
        self.assertFalse(rep["passed"])
        self.assertTrue(any("题注与计划不一致" in f for f in rep["failures"]), rep["failures"])

    def test_caption_plan_ok(self):
        blob1 = build(self.path)
        blob2 = png_bytes(1800, 2256)
        plan = self.write_plan(
            [
                dict(
                    page=1,
                    cid="TestA",
                    desc="",
                    exp="MOCK001",
                    kind="1H",
                    note="",
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=10,
                    media_sha256=hashlib.sha256(blob1).hexdigest(),
                ),
                dict(
                    page=2,
                    cid="TestA",
                    desc="",
                    exp="MOCK001",
                    kind="1H",
                    note="",
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=12,
                    media_sha256=hashlib.sha256(blob2).hexdigest(),
                ),
            ]
        )
        rep = qc_atlas.analyze(self.path, plan_path=plan)
        self.assertTrue(rep["passed"], rep["failures"])

    def test_plan_digest_mismatch(self):
        build(self.path)
        plan = self.write_plan(
            [
                dict(
                    page=1,
                    cid="TestA",
                    desc="",
                    exp="MOCK001",
                    kind="1H",
                    note="",
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=10,
                    media_sha256="0" * 64,
                ),
                dict(
                    page=2,
                    cid="TestA",
                    desc="",
                    exp="MOCK001",
                    kind="1H",
                    note="",
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=12,
                ),
            ]
        )
        rep = qc_atlas.analyze(self.path, plan_path=plan)
        self.assertTrue(any("图片与计划不一致" in f for f in rep["failures"]), rep["failures"])

    def test_annex_before_record(self):
        """未编号附加页必须排在本化合物原始实验记录之前。"""
        build(self.path)
        plan = self.write_plan(
            [
                dict(
                    page=1,
                    cid="TestA",
                    desc="",
                    exp="MOCK001",
                    kind="记录",
                    note="",
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=10,
                ),
                dict(
                    page=2,
                    cid="TestA",
                    desc="示例产物",
                    exp="MOCK002",
                    kind="记录",
                    note="",
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=8,
                ),
            ]
        )
        rep = qc_atlas.analyze(self.path, plan_path=plan)
        self.assertTrue(
            any("没排在本化合物原始实验记录之前" in f for f in rep["failures"]), rep["failures"]
        )

    def test_crop_edge_ink(self):
        """裁切框外仍有连续墨迹（切到内容）必须报出。"""
        rep = self.check(src=(0, 29378, 0, 0), px=(1800, 2250), band=(600, 661))
        self.assertFalse(rep["passed"], rep["failures"])
        self.assertTrue(any("裁切边界" in f for f in rep["failures"]), rep["failures"])

    def test_crop_edge_suspect_only(self):
        """框外只有一小段墨迹时只列入待目视可疑页，不判不过。"""
        rep = self.check(src=(0, 29378, 0, 0), px=(1800, 2250), dash=(600, 661, 40, 90))
        self.assertTrue(rep["passed"], rep["failures"])
        self.assertEqual(rep["crop_edges"]["suspect"], 1, rep["crop_edges"])
        self.assertEqual(rep["crop_edges"]["cut"], 0, rep["crop_edges"])

    def test_shared_placeholder_exempt(self):
        """两页共用同一张空白占位图时不算重复图，单独列出。"""
        build(self.path, blank_duplicate=True)
        rep = qc_atlas.analyze(self.path)
        self.assertFalse(any("完全重复的图片" in f for f in rep["failures"]), rep["failures"])
        self.assertEqual(len(rep["shared_placeholder"]), 1, rep["shared_placeholder"])

    def test_capped_width_matches_plan(self):
        """按计划降宽的页不算超宽，并列入降宽清单。"""
        cx = 5190000  # 14.42 cm
        build(self.path, cx=cx)
        plan = self.write_plan(
            [
                dict(
                    page=1,
                    cid="TestA",
                    desc="",
                    exp="MOCK001",
                    kind="1H",
                    note="",
                    cx=cx,
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=10,
                ),
                dict(
                    page=2,
                    cid="TestA",
                    desc="",
                    exp="MOCK001",
                    kind="1H",
                    note="",
                    cx=cx,
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=12,
                ),
            ]
        )
        rep = qc_atlas.analyze(self.path, plan_path=plan)
        self.assertTrue(rep["passed"], rep["failures"])
        self.assertEqual(rep["capped"]["count"], 2, rep["capped"])

    def test_capped_width_must_match_plan(self):
        """文档里的显示宽度与计划不一致时必须报出。"""
        build(self.path, cx=5190000)
        plan = self.write_plan(
            [
                dict(
                    page=1,
                    cid="TestA",
                    desc="",
                    exp="MOCK001",
                    kind="1H",
                    note="",
                    cx=CX,
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=10,
                ),
                dict(
                    page=2,
                    cid="TestA",
                    desc="",
                    exp="MOCK001",
                    kind="1H",
                    note="",
                    cx=CX,
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=12,
                ),
            ]
        )
        rep = qc_atlas.analyze(self.path, plan_path=plan)
        self.assertTrue(any("显示宽度" in f for f in rep["failures"]), rep["failures"])

    def test_inherited_duplicate_is_listed_not_failed(self):
        """合册本身就把同一张图挂在两页时，沿用合册、只登记，不判不过。"""
        blob = build(self.path, duplicate=True)
        digest = hashlib.sha256(blob).hexdigest()
        plan = self.write_plan(
            [
                dict(
                    page=1,
                    cid="TestA",
                    desc="",
                    exp="MOCK001",
                    kind="记录",
                    note="",
                    media_sha256=digest,
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=10,
                ),
                dict(
                    page=2,
                    cid="TestA",
                    desc="",
                    exp="MOCK001",
                    kind="记录",
                    note="",
                    media_sha256=digest,
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=12,
                ),
            ]
        )
        rep = qc_atlas.analyze(self.path, plan_path=plan)
        self.assertTrue(rep["passed"], rep["failures"])
        self.assertEqual(len(rep["duplicates"]["inherited"]), 1, rep["duplicates"])

    def test_introduced_duplicate_fails(self):
        """合册里没有的重复图必须判不过。"""
        build(self.path, duplicate=True)
        plan = self.write_plan(
            [
                dict(
                    page=1,
                    cid="TestA",
                    desc="",
                    exp="MOCK001",
                    kind="记录",
                    note="",
                    media_sha256="a" * 64,
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=10,
                ),
                dict(
                    page=2,
                    cid="TestA",
                    desc="",
                    exp="MOCK001",
                    kind="记录",
                    note="",
                    media_sha256="b" * 64,
                    caption="TestA（实验本MOCK001） 1H NMR",
                    hece_para=12,
                ),
            ]
        )
        rep = qc_atlas.analyze(self.path, plan_path=plan)
        self.assertFalse(rep["passed"])
        self.assertTrue(any("完全重复的图片" in f for f in rep["failures"]), rep["failures"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
