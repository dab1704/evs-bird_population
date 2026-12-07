"""Draws docs/img/architecture.svg (and .png with rsvg-convert) on a fixed grid.

Four columns, one per flow, so arrows run straight down without crossing:
  C1 3D birds  ·  C2 app shell  ·  C3 published trends  ·  C4 user's checklists
Run:  python docs/img/make_architecture.py && rsvg-convert -z 2 docs/img/architecture.svg -o docs/img/architecture.png
"""
import os
from xml.sax.saxutils import escape

W, H = 1240, 1056
COLW, GAP, X0 = 250, 46, 52
CX = [X0 + i * (COLW + GAP) for i in range(4)]          # left edge of each column
BOXH = 58
INK, MUTED = '#24323c', '#55636d'

BANDS = [  # (title, y, height, fill, stroke, title colour)
    ('1  External sources', 40, 108, '#f6f1e6', '#cdbf9e', '#6b5a2e'),
    ('2  Offline build pipeline (developer machine)', 168, 196, '#eef4f8', '#9fbcd1', '#1f4e6e'),
    ('3  Static site files (any static web host)', 384, 108, '#eff6ec', '#a9c7a0', '#2f5a27'),
    ('4  Browser runtime (all analysis runs client-side)', 512, 424, '#fbf1f1', '#e0a9a9', '#8e2b1b'),
]
LAYERS = [('Logic layer', 552, 236), ('Presentation layer', 804, 116)]

boxes = {}
def box(key, col, y, title, sub, w=COLW, dx=0, dashed=False):
    x = CX[col] + dx
    boxes[key] = (x, y, w, BOXH)
    lines = sub.split('\n')
    t = [f'<rect x="{x}" y="{y}" width="{w}" height="{BOXH}" rx="10" fill="#fff" stroke="{INK}" stroke-width="1.3"{" stroke-dasharray=\"6 4\"" if dashed else ""}/>',
         f'<text x="{x + w / 2}" y="{y + 20}" text-anchor="middle" font-weight="700" font-size="13.5" fill="{INK}">{escape(title)}</text>']
    for i, l in enumerate(lines):
        t.append(f'<text x="{x + w / 2}" y="{y + 36 + i * 14}" text-anchor="middle" font-size="11.5" fill="{MUTED}">{escape(l)}</text>')
    return '\n'.join(t)

def mid(k, side):
    x, y, w, h = boxes[k]
    return {'t': (x + w / 2, y), 'b': (x + w / 2, y + h), 'l': (x, y + h / 2), 'r': (x + w, y + h / 2)}[side]

arrows = []
def arrow(points, label=None, lx=None, ly=None, dashed=False, anchor='start'):
    d = 'M ' + ' L '.join(f'{px},{py}' for px, py in points)
    arrows.append(f'<path d="{d}" fill="none" stroke="{INK}" stroke-width="1.4" marker-end="url(#ah)"{" stroke-dasharray=\"6 4\"" if dashed else ""}/>')
    if label:
        for i, l in enumerate(label.split('\n')):
            arrows.append(f'<text x="{lx}" y="{ly + i * 13}" text-anchor="{anchor}" font-size="11" fill="{MUTED}" font-style="italic">{escape(l)}</text>')

parts = []
# bands
titles = []
for title, y, h, fill, stroke, tc in BANDS:
    parts.append(f'<rect x="24" y="{y}" width="{W - 48}" height="{h}" rx="14" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>')
    tw = len(title) * 8.4 + 16
    titles.append(f'<rect x="32" y="{y + 6}" width="{tw}" height="22" rx="6" fill="{fill}"/><text x="40" y="{y + 22}" font-size="15" font-weight="600" fill="{tc}">{escape(title)}</text>')
for title, y, h in LAYERS:
    parts.append(f'<rect x="38" y="{y}" width="{W - 76}" height="{h}" rx="11" fill="#fff" fill-opacity="0.55" stroke="#e8c4c4" stroke-width="1"/>')
    titles.append(f'<text x="52" y="{y + 19}" font-size="12.5" font-weight="600" fill="#8e2b1b">{escape(title)}</text>')
# column headings
for i, h in enumerate(['3D birds', 'App shell', 'Published trends', "User's checklists"]):
    parts.append(f'<text x="{CX[i] + COLW / 2}" y="30" text-anchor="middle" font-size="12" font-weight="600" fill="{MUTED}" letter-spacing="0.5">{escape(h.upper())}</text>')

# 1 sources
parts.append(box('spec', 0, 76, 'Species specifications', 'body shape · colours · flap speed\n(project team)'))
parts.append(box('soib', 2, 76, 'SoIB Partnership results', 'GitHub, MIT licence\nnational · 28 states · yearly index'))
parts.append(box('ebird', 3, 76, 'eBird export', "EBD or My eBird Data\n(user's own file, read locally)"))
# 2 build
parts.append(box('blend', 0, 204, 'bird_builder.py', 'Blender 5.3 via MCP add-on\nmodel · colour · rig · animate'))
parts.append(box('pack', 0, 292, 'pack_models.sh', 'gltf-transform meshopt\n3.5 MB → 0.8 MB, base64'))
parts.append(box('bdata', 2, 204, 'build_soib_data.py', 'select 942 species · join states\nyearly index + projections'))
# 3 static
parts.append(box('bj', 0, 420, 'birds.json', '6 animated glTF models\nvertex colours'))
parts.append(box('shell', 1, 420, 'index.html', 'UI, styles and logic\nin one file'))
parts.append(box('sj', 2, 420, 'soib.json + states.json', '942 species · 28 states\nSoIB latest update (to 2025)'))
# 4 logic
parts.append(box('three', 0, 584, '3D engine (three.js)', 'GLTFLoader + Meshopt · sky shader\nflight paths · AnimationMixer'))
parts.append(box('stage', 1, 584, 'Stage controller', 'scroll position → active section\n3D on/off (lite mode)'))
parts.append(box('atlasE', 2, 584, 'Atlas engine', 'search · filter · sort · state join\nBTO-style alert rule'))
parts.append(box('trend', 3, 584, 'Trend engine', 'parse · effort filter · cloglog GLM\n25 km bootstrap ×100 · labels'))
parts.append(box('valid', 3, 700, 'Validation module', 'our trend vs SoIB current trend\nagreement table'))
# 4 presentation
parts.append(box('sky', 0, 838, '3D sky and birds', 'hero flight · bird per species\ndrag to turn'))
parts.append(box('stories', 1, 838, 'Species stories + Compare', '6 birds · yearly trend charts\nalerts · local names · Karnataka'))
parts.append(box('atlasV', 2, 838, 'Atlas view', '942 species · state filter\nspecies dialog · CSV copy'))
parts.append(box('explV', 3, 838, 'Explorer view', 'filters · campus mode · chart\nsteps table · validation'))
# outside
parts.append(box('links', 1, 966, 'Outbound links', 'SoIB factsheets · eBird · xeno-canto', w=COLW * 2 + GAP, dashed=True))

# column 1: 3D
arrow([mid('spec', 'b'), mid('blend', 't')])
arrow([mid('blend', 'b'), mid('pack', 't')], '6 × .glb', mid('blend', 'b')[0] + 8, 278)
arrow([mid('pack', 'b'), mid('bj', 't')])
arrow([mid('bj', 'b'), mid('three', 't')], 'fetch', mid('bj', 'b')[0] + 8, 506)
arrow([mid('three', 'b'), mid('sky', 't')])
# column 2: shell
arrow([mid('shell', 'b'), mid('stage', 't')], 'loads', mid('shell', 'b')[0] + 8, 506)
arrow([mid('stage', 'l'), mid('three', 'r')], 'active', CX[1] - GAP / 2, 604, anchor='middle')
# column 3: trends
arrow([mid('soib', 'b'), mid('bdata', 't')], 'CSV results', mid('soib', 'b')[0] + 8, 160)
arrow([mid('bdata', 'b'), (mid('bdata', 'b')[0], 420)])
arrow([mid('sj', 'b'), mid('atlasE', 't')], 'fetch', mid('sj', 'b')[0] + 8, 506)
arrow([mid('atlasE', 'b'), mid('atlasV', 't')])
xa = CX[2] + 40
arrow([(xa, 642), (xa, 760), (CX[1] + COLW - 40, 760), (CX[1] + COLW - 40, 838)], '6 featured species', CX[1] + COLW - 32, 754)
# sj -> validation through the C3/C4 gutter
gx = CX[3] - GAP / 2
arrow([mid('sj', 'r'), (gx, mid('sj', 'r')[1]), (gx, mid('valid', 'l')[1]), mid('valid', 'l')], 'SoIB current trends', gx + 8, 474, anchor='start')
# column 4: user
arrow([mid('ebird', 'b'), mid('trend', 't')], 'FileReader\n(never uploaded)', mid('ebird', 'b')[0] + 8, 300)
arrow([mid('trend', 'b'), mid('valid', 't')])
arrow([mid('valid', 'b'), mid('explV', 't')])
rx = CX[3] + COLW + 14
arrow([(CX[3] + COLW, 613), (rx, 613), (rx, 867), (CX[3] + COLW, 867)], '%/yr · 95%\nrange · verdict', rx + 4, 740, anchor='start')
# links
arrow([mid('stories', 'b'), (mid('stories', 'b')[0], 966)], dashed=True)
arrow([mid('atlasV', 'b'), (mid('atlasV', 'b')[0], 966)], dashed=True)

svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W + 60} {H}" width="{W + 60}" height="{H}" font-family="Helvetica, Arial, sans-serif">
<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{INK}"/></marker></defs>
<rect width="100%" height="100%" fill="#fff"/>
<text x="24" y="{H - 14}" font-size="11" fill="{MUTED}">Bird Trend Explorer — system architecture. Solid arrows: data flow. Dashed: links out to external sites.</text>
{chr(10).join(parts)}
{chr(10).join(arrows)}
{chr(10).join(titles)}
</svg>'''
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'architecture.svg')
open(out, 'w').write(svg)
print('wrote', out)
