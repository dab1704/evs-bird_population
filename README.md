# Bird Trend Explorer

**Bird Population Survey Over Time using Citizen-Science Data**
Environmental Science / Mini Project, Department of CSE, BMS Institute of Technology & Management, 2026–27

Bird Trend Explorer shows how India's birds are changing, using results from **State of India's Birds (SoIB)**, and lets anyone test the trend method on their own **eBird** checklists. Six species fly through the page as animated 3D birds built in Blender. Every number comes from SoIB's published results or is calculated in your browser.

> Of the 346 species with a clear long-term trend in SoIB's latest update, 230 (66%) have declined.

![System architecture](docs/img/architecture.png)

## Features

- **Six species stories** with animated 3D birds, SoIB's yearly trend index (pre-2000 to 2025) with 95% intervals, SoIB's projection to 2033, decline alerts, plain-language summaries, Hindi, Kannada and Bengali names, and the Karnataka trend.
- **Heat map of India** for 939 species: SoIB's modelled occupancy in 25 km cells, with a month slider and Play button showing migrants arrive and leave, a year slider tied to SoIB's abundance index, state breakdowns, and optional synthesised birdsong.
- **Atlas of 942 species**: search, filter by state (28 states), habitat and trend, sort, open a yearly chart for any species, and copy the list as CSV.
- **Trend explorer** for eBird files, step by step:
  1. Complete checklists with an effort filter
  2. A cloglog model with list length
  3. 25 km cell-month subsampling repeated 100 times
  4. Leave-one-year-out checks and SoIB-style labels
- **Validation** against SoIB: on the simulated sample, 28 of 29 species agree in direction.
- **Campus mode** for the Campus Bird Count (12–15 February 2027).
- **3D on/off** switch for slow phones.
- Light and dark themes.

| Atlas | Explorer |
|---|---|
| ![Atlas](docs/img/screenshot_atlas.png) | ![Explorer](docs/img/screenshot_explorer.png) |

## Run it locally

No build step is needed: the site is the files in `web/` (the page, three JSON files and `web/map/`).

```bash
git clone https://github.com/dab1704/evs-bird_population.git
cd evs-bird_population/web
python3 -m http.server 8000
# open http://localhost:8000
```

Opening `index.html` directly from disk will not work: the page loads its JSON with `fetch`, which needs a web server. An internet connection is needed for three.js (from jsDelivr) and fonts.

To try the explorer, click **Load simulated sample**, or use your own data:
- **Your checklists:** download them from eBird → My eBird → Download My Data.
- **A whole state:** request the eBird Basic Dataset for it from ebird.org/data/download.

## Rebuild the data

```bash
git clone --depth 1 --filter=blob:limit=5m --sparse https://github.com/stateofindiasbirds/soib_2023.git soib
cd soib && git sparse-checkout set --no-cone '/01_analyses_full/results/SoIB_main.csv' \
  '/01_analyses_full/results/past/SoIB_main_2023.csv' '/01_analyses_full/results/trends.csv' \
  '/01_analyses_states/*/results/SoIB_main.csv' && cd ..
python3 pipeline/data/build_soib_data.py soib web
# range heat map (also needs: git sparse-checkout add '/00_data/soibV2GridsIN_habMasksAdded.geojson'
#   '/01_analyses_full/data_rangemap_toplot.csv' '/01_analyses_full/data_rangemap_info4state.RData'; pip install pyreadr)
python3 pipeline/data/build_range_map.py soib web
```

## Rebuild the 3D birds

```bash
blender --background --python pipeline/blender/bird_builder.py -- pipeline/blender/models
bash pipeline/models/pack_models.sh pipeline/blender/models   # needs Node.js (npx)
```

## Repository layout

```
web/                  the site: index.html + soib.json, states.json, birds.json, map/ (range heat map)
pipeline/data/        build_soib_data.py: SoIB results → JSON; build_range_map.py: SoIB range maps → web/map/
pipeline/blender/     bird_builder.py: procedural, animated 3D birds for Blender
pipeline/models/      pack_models.sh: meshopt compression + base64 packing
docs/ARCHITECTURE.md  system architecture, modules, trend method, design decisions
docs/img/             architecture diagram, data flow diagrams, screenshots
docs/presentations/   Research Methodology and Mini Project Review-2 decks
```

## Method and limits

The trend unit is the **checklist**, not the bird, because raw sightings rise with the number of birders. Trends show **reporting frequency, not population size**, and are most reliable for common, widespread species. Nothing is mapped finer than state level. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full method.

## Team

- Debangshu Banerjee (1BY24CS068)
- Rishik (1TD24CS232)
- Swabhiman Swain (1TE24CS293)

Guide: **Prof. Yamuna B.R**, Assistant Professor, Department of CSE, BMSIT&M.

## Data and references

- SoIB Partnership. State of India's Birds results and code (latest update, data to 2025). MIT licence. https://github.com/stateofindiasbirds/soib_2023. See [DATA_NOTICE.md](DATA_NOTICE.md).
- SoIB Partnership (2023). *State of India's Birds 2023: Range, trends and conservation status.* https://stateofindiasbirds.in
- Viswanathan, A. et al. (2025). State of India's Birds 2023: a framework to leverage semi-structured citizen science for bird conservation. *Ecosphere* 16(7), e70290.
- Johnston, A. et al. (2021). Analytical guidelines to increase the value of community science data. *Diversity and Distributions* 27(7), 1265–1277.
- Boersch-Supan, P.H., Trask, A.E. & Baillie, S.R. (2019). Robustness of simple avian population trend models for semi-structured citizen science data is species-dependent. *Biological Conservation* 240, 108286.
- Sullivan, B.L. et al. (2009). eBird: a citizen-based bird observation network in the biological sciences. *Biological Conservation* 142, 2282–2292.

## Licence

Code: MIT (see [LICENSE](LICENSE)). Trend data: © The SoIB Partnership, MIT licence (see [DATA_NOTICE.md](DATA_NOTICE.md)). The 3D birds are procedural illustrations made for this project, not scans of real birds.
