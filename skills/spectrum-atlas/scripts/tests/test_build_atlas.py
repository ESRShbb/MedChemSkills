# -*- coding: utf-8 -*-
"""build_atlas.py 的解析与页序门。

覆盖六类题注写法、未编号附加页的最长前缀挂载、题注与图同段的老写法、
附加页必须排在本化合物原始实验记录之前、以及 --from 的区间切分。
不读真实合册，只用合成的最小 docx 与页面列表。
"""

import numpy as np
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build_atlas as B

W = B.W
A = B.A
R = B.R
NS = (
    'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"'
)
FONT = '<w:rFonts w:ascii="Times New Roman" w:eastAsia="宋体" w:hAnsi="Times New Roman"/>'
SZ = '<w:sz w:val="24"/><w:szCs w:val="28"/>'


def run(text):
    return "<w:r><w:rPr>" + FONT + SZ + '</w:rPr><w:t xml:space="preserve">' + text + "</w:t></w:r>"


def drawing(rid):
    return (
        '<w:r><w:drawing><wp:inline><wp:extent cx="5292000" cy="5292000"/>'
        '<wp:docPr id="1" name="Picture 1"/>'
        '<a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic><pic:nvPicPr><pic:cNvPr id="0" name="i"/><pic:cNvPicPr/></pic:nvPicPr>'
        '<pic:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
        '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="5292000" cy="5292000"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic>'
        "</a:graphicData></a:graphic></wp:inline></w:drawing></w:r>" % rid
    )


def make_hece(path, items):
    """items: [(题注文字或 None, 媒体名或 None, 题注与图是否同段)]"""
    paras, rels = [], []
    for i, (caption, media, same) in enumerate(items, start=1):
        rid = "rId%d" % i
        if media:
            rels.append(
                '<Relationship Id="%s" Type="http://schemas.openxmlformats.org/'
                'officeDocument/2006/relationships/image" Target="media/%s"/>' % (rid, media)
            )
        body = ""
        if caption:
            body += run(caption)
        if media and same:
            body += drawing(rid)
            paras.append("<w:p>" + body + "</w:p>")
        else:
            if caption:
                paras.append("<w:p>" + body + "</w:p>")
            if media:
                paras.append("<w:p>" + drawing(rid) + "</w:p>")
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document '
        + NS
        + "><w:body>"
        + "".join(paras)
        + "<w:sectPr/></w:body></w:document>"
    )
    ct = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    pkg = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>"
    )
    doc_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(rels)
        + "</Relationships>"
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zo:
        zo.writestr("[Content_Types].xml", ct)
        zo.writestr("_rels/.rels", pkg)
        zo.writestr("word/document.xml", document)
        zo.writestr("word/_rels/document.xml.rels", doc_rels)


CASES = [
    (
        "TestA（MOCK006） 原始实验记录",
        dict(cls="ABC", cid="TestA", exp="MOCK006", kind="记录", desc="", extra="", note=""),
    ),
    (
        "TestAf（实验本MOCK004），IR（待补）",
        dict(cls="ABC", cid="TestAf", exp="MOCK004", kind="IR", desc="", extra="", note="待补"),
    ),
    (
        "MockRiver（实验本MOCK001） 原始实验记录（续页）",
        dict(cls="ABC", cid="MockRiver", exp="MOCK001", kind="记录", desc="", extra="", note="续页"),
    ),
    (
        "TestRain 示例甲酯（实验本MOCK008），原始实验记录",
        dict(cls="ABC", cid="TestRain", exp="MOCK008", kind="记录", desc="示例甲酯", extra="", note=""),
    ),
    (
        "DemoX（demo）（实验本MOCK005） 原始实验记录",
        dict(cls="ABC", cid="DemoX", exp="MOCK005", kind="记录", desc="", extra="（demo）", note=""),
    ),
    (
        "MockCloud 原始实验记录",
        dict(cls="D", cid="MockCloud", exp="", kind="记录", desc="", extra="", note=""),
    ),
    ("DemoY 1H NMR", dict(cls="D", cid="DemoY", exp="", kind="1H", desc="", extra="", note="")),
    (
        "MockSea 前序原始实验记录（实验本MOCK002）",
        dict(
            cls="E", cid="MockSea", exp="MOCK002", kind="记录", desc="前序原始实验记录", extra="", note=""
        ),
    ),
    (
        "未编号：TestAce示例产物（实验本MOCK009），IR",
        dict(cls="F", exp="MOCK009", kind="IR", desc="", extra="", note=""),
    ),
]

CAPTION_TEXT = [
    ("TestA（MOCK006） 原始实验记录", "TestA（实验本MOCK006） 原始实验记录"),
    ("TestAg（MOCK011） ¹H NMR", "TestAg（实验本MOCK011） 1H NMR"),
    ("TestAf（实验本MOCK004），IR（待补）", "TestAf（实验本MOCK004） IR（待补）"),
    (
        "MockRiver（实验本MOCK001） 原始实验记录（续页）",
        "MockRiver（实验本MOCK001） 原始实验记录（续页）",
    ),
    (
        "TestRain 示例甲酯（实验本MOCK008），原始实验记录",
        "TestRain 示例甲酯（实验本MOCK008） 原始实验记录",
    ),
    ("DemoX（demo）（实验本MOCK005） 原始实验记录", "DemoX（demo）（实验本MOCK005） 原始实验记录"),
    ("MockCloud 原始实验记录", "MockCloud 原始实验记录"),
    ("DemoY 1H NMR", "DemoY 1H NMR"),
    ("MockSea 前序原始实验记录（实验本MOCK002）", "MockSea 前序原始实验记录（实验本MOCK002）"),
]


class BuildAtlasTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="build_atlas_")
        self.path = os.path.join(self.tmp, "hece.docx")

    def test_parse_classes(self):
        for raw, want in CASES:
            got = B.parse_caption(raw)
            self.assertIsNotNone(got, raw)
            for k, v in want.items():
                key = "cid" if k == "cid" else k
                gotv = got["cid_raw"] if k == "cid" else got[k]
                self.assertEqual(gotv, v, "%s 的 %s: %r != %r" % (raw, key, gotv, v))

    def test_caption_text(self):
        for raw, want in CAPTION_TEXT:
            e = B.parse_caption(raw)
            self.assertEqual(B.caption_text(dict(e, cid=e["cid_raw"])), want, raw)

    def test_modality_with_note_keeps_superscript_text(self):
        e = B.parse_caption("MockStone（实验本MOCK003），13C NMR（待补）")
        self.assertEqual(e["note"], "待补")
        self.assertEqual(
            B.caption_text(dict(e, cid="MockStone")), "MockStone（实验本MOCK003） 13C NMR（待补）"
        )

    def test_annex_longest_prefix(self):
        items = []
        for cid, exp in [
            ("TestA", "MOCK006"),
            ("TestAble", "MOCK016"),
            ("TestAce", "MOCK010"),
            ("TestFox", "MOCK013"),
            ("DemoZ", "MOCK017"),
        ]:
            items.append(("%s（实验本%s） 原始实验记录" % (cid, exp), "m_%s.png" % cid, False))
        items.append(("未编号：TestAce示例产物（实验本MOCK009），原始实验记录", "m_f1.png", True))
        items.append(("未编号：TestAble示例酰胺（实验本MOCK015），原始实验记录", "m_f2.png", False))
        items.append(("未编号：TestFox示例叔丁酯（实验本MOCK012），原始实验记录", "m_f3.png", False))
        items.append(("未编号：DemoZ示例甲酯（实验本MOCK014），原始实验记录", "m_f4.png", False))
        make_hece(self.path, items)
        pages, skipped = B.read_atlas_pages(self.path)
        self.assertEqual(len(pages), 9, skipped)
        got = [(p["cid"], p["desc"], p["media"]) for p in pages]
        self.assertIn(("TestAce", "示例产物", "word/media/m_f1.png"), got)
        self.assertIn(("TestAble", "示例酰胺", "word/media/m_f2.png"), got)
        self.assertIn(("TestFox", "示例叔丁酯", "word/media/m_f3.png"), got)
        self.assertIn(("DemoZ", "示例甲酯", "word/media/m_f4.png"), got)
        self.assertEqual([desc for cid, desc, _ in got if cid == "TestA"], [""])
        plan = B.build_plan(pages)
        order = [c for c, _ in plan]
        self.assertEqual(order, ["TestA", "TestAble", "TestAce", "TestFox", "DemoZ"])
        for cid, entries in plan:
            kinds = [e["desc"] or e["kind"] for e in entries]
            if len(kinds) > 1:
                self.assertEqual(
                    kinds[0].endswith("产物")
                    or kinds[0].endswith("酰胺")
                    or kinds[0].endswith("叔丁酯")
                    or kinds[0].endswith("甲酯"),
                    True,
                    "%s 的附加页没排在最前: %s" % (cid, kinds),
                )
                self.assertEqual(kinds[-1], "记录", "%s 的原始实验记录不在附加页之后" % cid)

    def test_annex_before_record_order(self):
        pages = [
            dict(
                cls="ABC", cid="TestRain", desc="", extra="", exp="MOCK008", kind="记录", note="", para=10
            ),
            dict(
                cls="ABC", cid="TestRain", desc="", extra="", exp="MOCK008", kind="1H", note="", para=12
            ),
            dict(
                cls="ABC",
                cid="TestRain",
                desc="示例甲酯",
                extra="",
                exp="MOCK007",
                kind="记录",
                note="",
                para=8,
            ),
        ]
        plan = B.build_plan(pages)
        self.assertEqual(
            [e["desc"] or e["kind"] for _, es in plan for e in es], ["示例甲酯", "记录", "1H"]
        )

    def test_from_slice(self):
        items = []
        for cid in ("TestA", "TestB", "TestC"):
            items.append(("%s（实验本MOCK000） 原始实验记录" % cid, "m_%s.png" % cid, False))
        make_hece(self.path, items)
        pages, _ = B.read_atlas_pages(self.path)
        plan = B.build_plan(pages)
        self.assertEqual([c for c, _ in plan], ["TestA", "TestB", "TestC"])
        self.assertEqual([c for c, _ in B.build_plan(pages, start="TestB")], ["TestB", "TestC"])
        self.assertEqual([c for c, _ in B.build_plan(pages, wanted=["TestC"])], ["TestC"])

    def test_unknown_modality_is_reported(self):
        make_hece(
            self.path,
            [
                ("TestA（实验本MOCK000） 紫外", "m.png", False),
                ("TestA（实验本MOCK000） 原始实验记录", "m2.png", False),
            ],
        )
        pages, skipped = B.read_atlas_pages(self.path)
        self.assertEqual([p["kind"] for p in pages], ["记录"])
        self.assertEqual([s["why"] for s in skipped], ["not-caption", "unpaired-image"])

    def test_same_paragraph_caption_and_image(self):
        make_hece(
            self.path,
            [
                ("TestA（实验本MOCK006） 原始实验记录", "m1.png", True),
                ("TestA（实验本MOCK006） ¹H NMR", "m2.png", False),
            ],
        )
        pages, skipped = B.read_atlas_pages(self.path)
        self.assertEqual(
            [(p["kind"], p["media"]) for p in pages],
            [("记录", "word/media/m1.png"), ("1H", "word/media/m2.png")],
        )

    def test_fit_size_keeps_normal_page(self):
        """纵横比正常的页保持 14.7 cm 原样。"""
        cy = int(B.CX * 1.5)
        self.assertEqual(B.fit_size(B.CX, cy), (B.CX, cy, False))
        self.assertEqual(B.fit_size(B.CX, B.CY_MAX_EMU)[2], False)

    def test_fit_size_caps_tall_page(self):
        """超高页按比例降宽，压到 CY_MAX_CM 以内且保持纵横比。"""
        cy = int(B.CX * 1.6561)
        ncx, ncy, capped = B.fit_size(B.CX, cy)
        self.assertTrue(capped)
        self.assertLess(ncx, B.CX)
        self.assertLessEqual(ncy, B.CY_MAX_EMU)
        self.assertLess(abs(ncy / float(ncx) - cy / float(B.CX)), 0.001)

    def test_pagebreak_is_tight(self):
        """分页符段落不能占满一行网格高度，否则超高页会溢出成两页。"""
        self.assertIn('<w:br w:type="page"/>', B.PAGEBREAK)
        self.assertIn('<w:spacing w:line="1" w:lineRule="exact"/>', B.PAGEBREAK)
        self.assertIn('<w:snapToGrid w:val="0"/>', B.PAGEBREAK)

    def _canvas(self, boxes, w=2000, h=2000):
        """按给定 (起行, 止行, 起列, 止列) 画墨迹块，返回灰度图。"""
        g = np.full((h, w), 255, dtype=np.int16)
        for y0, y1, x0, x1 in boxes:
            g[y0 : y1 + 1, x0 : x1 + 1] = 0
        return g

    def test_band_then_content_trims_to_content(self):
        """顶部横跨版面的色带之后是内容时，裁到内容块上沿。"""
        g = self._canvas([(80, 90, 100, 1200), (200, 260, 200, 400)])
        self.assertEqual(200, B.top_band_cut(g))

    def test_content_overlapping_band_is_not_trimmed(self):
        """内容块紧贴色带（起点在色带底边附近）时宁可不裁。"""
        g = self._canvas([(80, 90, 100, 1200), (95, 200, 1300, 1500)])
        self.assertIsNone(B.top_band_cut(g))

    def test_narrow_top_marks_are_not_band(self):
        """顶部只有窄笔迹、没有横跨色带时不做顶端裁切。"""
        g = self._canvas([(80, 90, 100, 300), (200, 260, 200, 400)])
        self.assertIsNone(B.top_band_cut(g))

    def test_thick_top_block_is_not_band(self):
        """顶部厚块（超过 3% 高）视作内容而不是色带，放弃裁切。"""
        g = self._canvas([(80, 200, 100, 1200), (220, 260, 200, 400)])
        self.assertIsNone(B.top_band_cut(g))

    def test_content_beyond_cap_is_not_trimmed(self):
        """色带与内容间距过大（超过裁切上限）时放弃裁切。"""
        g = self._canvas([(80, 90, 100, 1200), (270, 290, 200, 400)])
        self.assertIsNone(B.top_band_cut(g))


if __name__ == "__main__":
    unittest.main(verbosity=2)
