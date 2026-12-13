# -*- coding: utf-8 -*-
"""生成「裁切线上方还有什么」图版：红线=裁切线，蓝框=被剔掉的区域。

用来回答「顶端裁切到底有没有切到内容」：每格是一页图片的顶端条带，框外若只有扫描色带/
页边色条就正常，若出现手写结构或标题行就是切到内容。

用法：
  python cutline_sheets.py --plan <plan.json> --docx <docx> --out <目录>
  可选 --pages 1,2,3 指定页；--min-area 150 框外墨迹块面积下限；--near 3 裁切线±N行有墨也算；
       --per-sheet 12 每版页数；--all 直接看全部裁切页。
默认页集 = 框外有「非细横条」墨迹的页 ∪ 裁切线极贴墨迹的页 ∪ --pages 指定页。
"""

import argparse, io, json, os, sys, zipfile

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_atlas import ink_blocks  # noqa: E402

INK = 235
WIDE_FRAC, THIN_FRAC, TOP_FRAC = 0.20, 0.03, 0.15


def page_rows(plan_path):
    plan = json.load(open(plan_path, encoding="utf-8"))
    return {r["page"]: r for r in plan["rows"]}


def load_gray(z, page, media):
    ext = media.rsplit(".", 1)[-1]
    with z.open("word/media/image_%03d.%s" % (page, ext)) as fh:
        return np.asarray(Image.open(io.BytesIO(fh.read())).convert("L")).astype(np.int16)


def crop_box(row, w, h):
    c = row["crop"]
    l = int(round(c["l"] / 100000.0 * w))
    t = int(round(c["t"] / 100000.0 * h))
    r = w - 1 - int(round(c["r"] / 100000.0 * w))
    b = h - 1 - int(round(c["b"] / 100000.0 * h))
    return l, t, r, b


def scan(z, rows, min_area, near):
    """返回 (框外有大块墨迹的页, 裁切线极贴墨迹的页)。"""
    big, close = [], []
    for page, row in sorted(rows.items()):
        if not row.get("crop"):
            continue
        g = load_gray(z, page, row["media"])
        h, w = g.shape
        l, t, r, b = crop_box(row, w, h)
        span = r - l + 1
        if t > 0:
            above = g[:t, l : r + 1] < INK
            if above.any():
                worst = 0
                for blk in ink_blocks(above, t):
                    bw, bh = blk[3] - blk[2] + 1, blk[1] - blk[0] + 1
                    if bw >= WIDE_FRAC * span and bh <= THIN_FRAC * h and blk[0] <= TOP_FRAC * h:
                        continue
                    worst = max(worst, bw * bh)
                if worst >= min_area:
                    big.append((page, worst))
        if near:
            y0, y1 = max(t - near, 0), min(h, t + near + 1)
            if (g[y0:t, l : r + 1] < INK).any() or (g[t:y1, l : r + 1] < INK).any():
                close.append(page)
    return big, close


def cell(z, rows, page, cw):
    row = rows[page]
    ext = row["media"].rsplit(".", 1)[-1]
    with z.open("word/media/image_%03d.%s" % (page, ext)) as fh:
        im = Image.open(io.BytesIO(fh.read())).convert("RGB")
    w, h = im.size
    l, t, r, b = crop_box(row, w, h)
    y1 = min(h, max(t + int(0.02 * h), int(0.16 * h)))
    strip = im.crop((0, 0, w, y1)).copy()
    d = ImageDraw.Draw(strip)
    d.rectangle([l, 0, r, t], outline=(0, 80, 255), width=3)
    d.line([(l, t), (r, t)], fill=(255, 0, 0), width=3)
    strip = strip.resize((cw, max(40, int(y1 * cw / float(w)))), Image.LANCZOS)
    out = Image.new("RGB", (cw, strip.height + 16), (255, 255, 255))
    ImageDraw.Draw(out).text((2, 2), "p%d %s %s" % (page, row["cid"], row["kind"]), fill=(0, 0, 0))
    out.paste(strip, (0, 16))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--docx", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pages", default="")
    ap.add_argument("--min-area", type=int, default=150)
    ap.add_argument("--near", type=int, default=3)
    ap.add_argument("--per-sheet", type=int, default=12)
    ap.add_argument("--cols", type=int, default=3)
    ap.add_argument("--width", type=int, default=430)
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args(argv)

    rows = page_rows(args.plan)
    z = zipfile.ZipFile(args.docx)
    given = [int(x) for x in args.pages.replace(" ", "").split(",") if x]
    if args.all:
        pages = sorted(p for p, r in rows.items() if r.get("crop"))
        big, close = [], []
    else:
        big, close = scan(z, rows, args.min_area, args.near)
        pages = sorted({p for p, _ in big} | set(close) | set(given))
    os.makedirs(args.out, exist_ok=True)
    print(
        "框外有大块墨迹 %d 页，裁切线极贴墨迹 %d 页，合计出图 %d 页" % (len(big), len(close), len(pages))
    )
    for p, a in big:
        print("  第 %d 页 框外最大块 %d px" % (p, a))
    per, cols = args.per_sheet, args.cols
    for i in range(0, len(pages), per):
        batch = pages[i : i + per]
        cells = [cell(z, rows, p, args.width) for p in batch]
        ch = max(c.height for c in cells)
        rws = (len(cells) + cols - 1) // cols
        sheet = Image.new(
            "RGB", (args.width * cols + 8 * (cols - 1), ch * rws + 8 * (rws - 1)), (200, 200, 200)
        )
        for j, c in enumerate(cells):
            sheet.paste(c, ((j % cols) * (args.width + 8), (j // cols) * (ch + 8)))
        name = os.path.join(args.out, "sheet_%02d.png" % (i // per + 1))
        sheet.save(name)
        print("  %s  %s" % (name, " ".join(str(x) for x in batch)))
    json.dump(
        {"pages": pages, "big": [p for p, _ in big], "close": close},
        open(os.path.join(args.out, "pages.json"), "w", encoding="utf-8"),
        ensure_ascii=False,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
