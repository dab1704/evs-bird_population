"""Build the India range-map files for the website from SoIB's published range data.

Inputs (from github.com/stateofindiasbirds/soib_2023, MIT licence):
  00_data/soibV2GridsIN_habMasksAdded.geojson         25 km grid cells of India (GRID_G1)
  01_analyses_full/data_rangemap_toplot.csv          species x grid cell: status (YR/W/S/P), modelled occupancy
  01_analyses_full/data_rangemap_info4state.RData    species x grid cell -> state (needs: pip install pyreadr)

Outputs (in OUT/map/):
  grid.json        cell lattice positions, state of each cell, species index, monthly species richness
  sp_00.json ...   species shards; each species is base64 of 3-byte records
                   (uint16 little-endian cell index, then status<<6 | occupancy quantised to 0..63)

Usage:
  python pipeline/data/build_range_map.py SOIB_REPO_DIR WEB_DIR
"""
import base64, collections, csv, json, math, os, struct, sys

SOIB, WEB = sys.argv[1], sys.argv[2]
OUT = os.path.join(WEB, 'map')
os.makedirs(OUT, exist_ok=True)
STEP = 0.225          # SoIB G1 cells are 0.225 degree squares (about 25 km)
NSHARD = 16
STATUS = {'YR': 0, 'W': 1, 'S': 2, 'P': 3}

# How strongly each status is present in each month (Jan..Dec). An approximation of the
# Indian migration calendar: winter visitors Oct-Mar, summer visitors Apr-Sep, passage
# migrants in spring (Mar-Apr) and autumn (Aug-Nov). Shipped in grid.json so the page uses the same table.
MONTHS = [
    [1] * 12,                                                    # YR  year-round
    [1, 1, .7, .25, 0, 0, 0, 0, .1, .45, .85, 1],                # W   winter
    [0, 0, .2, .65, 1, 1, 1, 1, .75, .25, 0, 0],                 # S   summer
    [0, .1, .6, 1, .45, 0, 0, .3, .9, 1, .5, .1],                # P   passage
]


def points(o):
    if isinstance(o, dict):
        if 'coordinates' in o:
            yield from points(o['coordinates'])
        for q in o.get('geometries', []):
            yield from points(q)
    elif isinstance(o, list) and o and isinstance(o[0], (int, float)):
        yield o
    elif isinstance(o, list):
        for q in o:
            yield from points(q)


# --- grid lattice -------------------------------------------------------------------------
gj = json.load(open(os.path.join(SOIB, '00_data/soibV2GridsIN_habMasksAdded.geojson')))
boxes = {}
for f in gj['features']:
    p = list(points(f['geometry']))
    xs, ys = [a[0] for a in p], [a[1] for a in p]
    boxes[int(f['properties']['GRID_G1'])] = (min(xs), min(ys), max(xs), max(ys))
full = [b for b in boxes.values() if abs(b[2] - b[0] - STEP) < .01 and abs(b[3] - b[1] - STEP) < .01]
ox = sorted(round(b[0] % STEP, 4) for b in full)[len(full) // 2]
oy = sorted(round(b[1] % STEP, 4) for b in full)[len(full) // 2]
X0 = math.floor((min(b[0] for b in boxes.values()) - ox) / STEP) * STEP + ox
Y1 = math.ceil((max(b[3] for b in boxes.values()) - oy) / STEP) * STEP + oy
ids = sorted(boxes)
pos = {}
for g in ids:
    b = boxes[g]
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    pos[g] = (int((cx - X0) // STEP), int((Y1 - cy) // STEP))   # column, row (row 0 at the north)
assert len(set(pos.values())) == len(pos), 'two cells on one lattice square'
cols = max(c for c, r in pos.values()) + 1
rows = max(r for c, r in pos.values()) + 1
idx = {g: i for i, g in enumerate(ids)}

# --- states ---------------------------------------------------------------------------------
import pyreadr
st = pyreadr.read_r(os.path.join(SOIB, '01_analyses_full/data_rangemap_info4state.RData'))['info_state_spec_grid']
cnt = collections.defaultdict(collections.Counter)
for name, g in zip(st['ST_NM'], st['gridg1']):
    if g == g and name == name:
        cnt[int(g)][name] += 1
snames = sorted({n for c in cnt.values() for n in c})
cell_state = [snames.index(cnt[g].most_common(1)[0][0]) if g in cnt else -1 for g in ids]

# --- species ------------------------------------------------------------------------------
soib = {x['n']: x['c'] for x in json.load(open(os.path.join(WEB, 'soib.json')))['sp']}
recs = collections.defaultdict(list)
rich = [[0.0] * len(ids) for _ in range(12)]
for r in csv.DictReader(open(os.path.join(SOIB, '01_analyses_full/data_rangemap_toplot.csv'))):
    if r['gridg1'] in ('', 'NA') or r['occupancy'] in ('', 'NA'):
        continue
    g = int(r['gridg1'])
    if g not in idx:
        continue
    s, occ = STATUS[r['status']], float(r['occupancy'])
    recs[r['COMMON.NAME']].append((idx[g], s, occ))
    for m in range(12):
        rich[m][idx[g]] += occ * MONTHS[s][m]

names = sorted(recs)
species, shards = [], [dict() for _ in range(NSHARD)]
for k, n in enumerate(names):
    buf = bytearray()
    seen = collections.Counter()
    for i, s, occ in sorted(recs[n]):
        buf += struct.pack('<HB', i, s << 6 | min(63, round(occ * 63)))
        seen[s] += 1
    sh = k % NSHARD
    shards[sh][n] = base64.b64encode(bytes(buf)).decode()
    species.append([n, soib.get(n, ''), sh, [seen[0], seen[1], seen[2], seen[3]]])
for sh, d in enumerate(shards):
    json.dump(d, open(os.path.join(OUT, f'sp_{sh:02d}.json'), 'w'), separators=(',', ':'))

top = max(max(m) for m in rich)
rich16 = [base64.b64encode(struct.pack(f'<{len(ids)}H', *(round(v * 10) for v in m))).decode() for m in rich]
json.dump({
    'source': "SoIB Partnership, State of India's Birds range maps (latest update, data to 2025), MIT licence",
    'step': STEP, 'x0': round(X0, 4), 'y1': round(Y1, 4), 'cols': cols, 'rows': rows,
    'cells': [[*pos[g], cell_state[i]] for i, g in enumerate(ids)],
    'states': snames, 'species': species, 'months': MONTHS, 'richness_x10': rich16, 'richness_max': round(top, 1),
}, open(os.path.join(OUT, 'grid.json'), 'w'), separators=(',', ':'))

matched = sum(1 for s in species if s[1])
print(f'{len(ids)} cells ({cols}x{rows}), {len(names)} species ({matched} matched to soib.json), '
      f'{len(snames)} states, max richness {top:.0f}')
