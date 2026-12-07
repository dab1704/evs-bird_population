"""
Build web/soib.json and web/states.json from the SoIB Partnership's published results.

Source: https://github.com/stateofindiasbirds/soib_2023 (MIT licence)
Needs these files from that repository:
  01_analyses_full/results/SoIB_main.csv          latest national results
  01_analyses_full/results/past/SoIB_main_2023.csv SoIB 2023 statuses (for "what changed")
  01_analyses_full/results/trends.csv              yearly index values and projections
  01_analyses_states/<State>/results/SoIB_main.csv state results

Usage:
  git clone --depth 1 --filter=blob:limit=5m --sparse https://github.com/stateofindiasbirds/soib_2023.git soib
  cd soib && git sparse-checkout set --no-cone '/01_analyses_full/results/SoIB_main.csv' \
      '/01_analyses_full/results/past/SoIB_main_2023.csv' '/01_analyses_full/results/trends.csv' \
      '/01_analyses_states/*/results/SoIB_main.csv' && cd ..
  python pipeline/data/build_soib_data.py soib web
"""
import csv, glob, json, math, os, sys

SRC = sys.argv[1] if len(sys.argv) > 1 else 'soib'
OUT = sys.argv[2] if len(sys.argv) > 2 else 'web'


def rd(p):
    return list(csv.DictReader(open(p, encoding='latin-1')))


def num(v, d=1):
    try:
        f = float(v)
        return None if math.isnan(f) else round(f, d)
    except (TypeError, ValueError):
        return None


main = rd(f'{SRC}/01_analyses_full/results/SoIB_main.csv')
old = {r['eBird.Code']: r for r in rd(f'{SRC}/01_analyses_full/results/past/SoIB_main_2023.csv')}
series = {}
for t in rd(f'{SRC}/01_analyses_full/results/trends.csv'):
    series.setdefault(t['COMMON.NAME'], []).append(t)

species = []
for r in main:
    if r.get('Selected.SoIB') != 'X':
        continue
    name = r['eBird.English.Name.2025']
    o = old.get(r['eBird.Code'], {})
    s = series.get(name, [])
    fam = r['Family']
    species.append(dict(
        c=r['eBird.Code'], n=name, s=r['eBird.Scientific.Name.2025'],
        f=fam.split(' (')[-1].rstrip(')') if '(' in fam else fam,
        h=r['Habitat.Specialization'], m=r['Migratory.Status.Within.India'], e=r['Endemic.Region'],
        iu=r['IUCN.Category'], w=r['WPA.Schedule'], p=r['SoIB.Latest.Priority.Status'],
        lts=r['SoIB.Latest.Long.Term.Status'], cs=r['SoIB.Latest.Current.Status'], rs=r['SoIB.Latest.Range.Status'],
        lt=[num(r['longtermmean']), num(r['longtermlci']), num(r['longtermrci'])],
        ca=[num(r['currentslopemean'], 2), num(r['currentslopelci'], 2), num(r['currentsloperci'], 2)],
        rg=num(r['rangemean'], 0),
        o=[o.get('SOIBv2.Long.Term.Status', ''), o.get('SOIBv2.Current.Status', ''), o.get('SOIBv2.Priority.Status', '')],
        y=[[int(t['timegroups']), num(t['mean_std']), num(t['lci_std']), num(t['rci_std'])] for t in s if num(t['mean_std']) is not None],
        pj=[[int(t['timegroups']), num(t['mean_std_comb'])] for t in s if num(t['mean_std_comb']) is not None and int(t['timegroups']) >= 2015]))

states = {}
for p in sorted(glob.glob(f'{SRC}/01_analyses_states/*/results/SoIB_main.csv')):
    st = p.replace('\\', '/').split('/')[-3]
    rows = {}
    for r in rd(p):
        if r.get('Selected.SoIB') != 'X':
            continue
        lts, cs = r['SoIB.Latest.Long.Term.Status'], r['SoIB.Latest.Current.Status']
        if lts == 'Insufficient Data' and cs == 'Insufficient Data':
            continue
        rows[r['eBird.Code']] = [lts, num(r['longtermmean']), num(r['longtermlci']), num(r['longtermrci']),
                                 cs, num(r['currentslopemean'], 2), num(r['currentslopelci'], 2), num(r['currentsloperci'], 2),
                                 r['SoIB.Latest.Priority.Status']]
    if rows:
        states[st] = rows

os.makedirs(OUT, exist_ok=True)
json.dump(dict(v='SoIB latest update (data to 2025)', sp=species), open(f'{OUT}/soib.json', 'w'), separators=(',', ':'))
json.dump(states, open(f'{OUT}/states.json', 'w'), separators=(',', ':'))

clear_lt = [x for x in species if x['lts'] not in ('Insufficient Data', 'Trend Inconclusive', '')]
dec = [x for x in clear_lt if 'Decline' in x['lts']]
print(f'{len(species)} species, {len(states)} states; {len(dec)} of {len(clear_lt)} clear long-term trends are declines')
