"""Make two deliberately synthetic traces. No source spectra or network required."""

from pathlib import Path
import json
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def demo(root):
    root.mkdir(parents=True, exist_ok=False)
    rows = []
    for i, (kind, positions) in enumerate(
        [
            ("1H", [0.19, 0.204, 0.26, 0.263, 0.51, 0.64, 0.81, 0.818, 0.826]),
            ("13C", [0.08, 0.28, 0.33, 0.38, 0.41, 0.60, 0.71, 0.74, 0.86]),
        ]
    ):
        im = Image.new("RGB", (2200, 1480), "white")
        d = ImageDraw.Draw(im)
        ink, blue = "#163149", "#007E82"
        d.text(
            (85, 90), "SIMULATED   /   LAYOUT EXAMPLE", font=ImageFont.load_default(size=48), fill=blue
        )
        d.text(
            (85, 182), f"Trace {i + 1:02}     {kind} NMR", font=ImageFont.load_default(size=65), fill=ink
        )
        x = np.linspace(0, 1, 4000)
        y = sum(
            (0.43 + (j * 7 % 13) * 0.04) / (1 + ((x - p) / 0.00085) ** 2) for j, p in enumerate(positions)
        )
        d.line(list(zip(90 + x * 2000, 1190 - y * 880)), fill=ink, width=5)
        d.line((90, 1210, 2090, 1210), fill=blue, width=4)
        for k in range(11):
            d.line((90 + 200 * k, 1210, 90 + 200 * k, 1240), fill=blue, width=4)
            d.text(
                (90 + 200 * k, 1270),
                str((10 - k) * (20 if i else 1)),
                anchor="mt",
                font=ImageFont.load_default(size=36),
                fill=ink,
            )
        d.text((1080, 1370), "ppm", anchor="mt", font=ImageFont.load_default(size=40), fill=ink)
        name = f"trace-{i + 1}.png"
        im.save(root / name)
        rows.append(dict(id="Demo A", sample="Mock sample", kind=kind, image=name))
    (root / "input.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    demo(Path(sys.argv[1]))
