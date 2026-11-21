"""Compose PyMOL overview/site PNGs as an editable-annotation SVG."""
import argparse
import base64
import json
from pathlib import Path
from xml.sax.saxutils import escape
from PIL import Image


def compose(folder, target, title='Protein–ligand structure'):
    if target.exists():
        raise ValueError('Refusing to overwrite existing SVG')
    report = json.loads((folder / 'validation.json').read_text())
    if report.get('status') != 'passed' or not all(report.get('checks', {}).values()):
        raise ValueError('Render validation did not pass')
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="850" viewBox="0 0 1600 850">',
             '<rect width="1600" height="850" fill="white"/>',
             f'<text x="50" y="55" font-family="sans-serif" font-size="26">{escape(title)}</text>']
    boxes = []
    for filename, area in [('overview.png', (40, 105, 700, 680)), ('site.png', (850, 105, 710, 680))]:
        path = folder / filename
        with Image.open(path) as im:
            w, h = im.size
        x, y, aw, ah = area
        scale = min(aw/w, ah/h)
        px, py = x+(aw-w*scale)/2, y+(ah-h*scale)/2
        boxes.append((px, py, scale))
        data = base64.b64encode(path.read_bytes()).decode('ascii')
        parts.append(f'<image x="{px}" y="{py}" width="{w*scale}" height="{h*scale}" href="data:image/png;base64,{data}"/>')
    with Image.open(folder / 'ligand-mask.png') as mask, Image.open(folder / 'overview.png') as overview:
        if mask.size != overview.size or mask.mode != 'RGBA':
            raise ValueError('Mask dimensions/mode do not match overview')
        bbox = mask.getchannel('A').getbbox()
    if bbox is None:
        raise ValueError('Ligand mask is empty')
    x, y, scale = boxes[0]
    x0,y0,x1,y1 = bbox
    cx,cy = x+(x0+x1)*scale/2, y+(y0+y1)*scale/2
    rx,ry = (x1-x0)*scale/2+12, (y1-y0)*scale/2+12
    parts.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" stroke="#788690" stroke-width="2"/>')
    parts.append(f'<path d="M {cx+rx},{cy} L 830,{cy} L 830,445 L 855,445" fill="none" stroke="#788690" stroke-width="1.5"/>')
    parts += ['<text x="50" y="100" font-family="sans-serif" font-size="20">Overview</text>',
              '<text x="860" y="100" font-family="sans-serif" font-size="20">Binding-site view</text>', '</svg>']
    target.write_text('\n'.join(parts), encoding='utf-8')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--title', default='Protein–ligand structure')
    a = p.parse_args()
    compose(a.folder, a.output, a.title)
