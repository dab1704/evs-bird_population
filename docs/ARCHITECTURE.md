# System architecture

Bird Trend Explorer is a **static web application**. All data is prepared offline, then served as plain files; every calculation runs in the visitor's browser. There is no server-side code, no database and no account system.

![System architecture](img/architecture.png)

*Source: [`img/architecture.svg`](img/architecture.svg), drawn by [`img/make_architecture.py`](img/make_architecture.py).*

The diagram has four layers (top to bottom) and four columns, one per flow of data (left to right):

| Column | What flows through it |
|---|---|
| **3D birds** | Species specifications → Blender build → compressed models → 3D engine → animated sky |
| **App shell** | `index.html` → stage controller, which tells the 3D engine which bird to show |
| **Published trends** | SoIB results → data build → JSON → atlas engine → species stories and atlas |
| **User's checklists** | eBird file → trend engine → validation → explorer view |

## 1. External sources

| Source | Used for | Licence / terms |
|---|---|---|
| [SoIB Partnership results](https://github.com/stateofindiasbirds/soib_2023) | National and state trends for 942 species, yearly index values, SoIB projections | MIT. Notice kept in [`../DATA_NOTICE.md`](../DATA_NOTICE.md) |
| eBird export (EBD or "Download My Data") | The user's own checklists for the explorer | eBird terms. The file is read in the browser only; raw records are never shown or uploaded |
| Species specifications | Shape, colours and flight settings for the six 3D birds | Written by the project team |

## 2. Offline build pipeline

These run once on a developer machine; their outputs are committed in `web/`.

| Step | Script | Input → output |
|---|---|---|
| Data build | [`pipeline/data/build_soib_data.py`](../pipeline/data/build_soib_data.py) | SoIB CSVs → `web/soib.json` (942 species, 728 KB) and `web/states.json` (28 states, 175 KB) |
| 3D build | [`pipeline/blender/bird_builder.py`](../pipeline/blender/bird_builder.py) | Species specifications → six animated `.glb` files. Runs in Blender 5.3 (it was driven through the Blender MCP add-on during the project) |
| Range map build | [`pipeline/data/build_range_map.py`](../pipeline/data/build_range_map.py) | SoIB range-map tables and grid → `web/map/` |
| Model packing | [`pipeline/models/pack_models.sh`](../pipeline/models/pack_models.sh) | `.glb` files → meshopt compression (about 3.5 MB → 0.8 MB) → base64 in `web/birds.json` |

How the 3D birds are built: each bird is lofted from elliptical cross-sections (body, head, beak), with airfoil-shaped inner and outer wings, separate flight feathers along the trailing edge, a feathered tail and per-vertex colours computed from species colour functions. The wings are animated with a 24-frame flap cycle; the page slows the cycle down or holds it to make the bird glide. Models are packed as base64 because the artifact host does not serve `.glb` files directly.

## 3. Static site files

| File | Size | Contents |
|---|---|---|
| `web/index.html` | 85 KB | All markup, styles and JavaScript |
| `web/soib.json` | 728 KB | Per species: names, habitat, migratory status, IUCN and WPA status, priority, long-term and current trend with 95% intervals, range size, SoIB 2023 statuses, yearly index series, SoIB projections |
| `web/states.json` | 175 KB | Per state, per species: long-term and current trend with intervals, categories, priority |
| `web/birds.json` | 1.1 MB | Six meshopt-compressed glTF models, base64 |
| `web/map/grid.json` | 316 KB | 6,253 grid cells (25 km) on a 0.225° lattice, state of each cell, species index, monthly species richness, month-by-status table |
| `web/map/sp_00–15.json` | 4.3 MB in 16 shards | Per species: cell, seasonal status and modelled occupancy, 3 bytes per cell; loaded only when a species is picked |

Libraries are loaded from jsDelivr at runtime: three.js 0.170 with `GLTFLoader`, `MeshoptDecoder` and `RoomEnvironment`. Fonts come from Google Fonts.

## 4. Browser runtime

### Logic layer

| Module | Responsibility |
|---|---|
| **Stage controller** | An `IntersectionObserver` tracks which section is in view (hero, one of six species, compare, atlas, explorer) and tells the 3D engine. Also owns the "3D on/off" lite mode, remembered in `localStorage` and switched on automatically when the browser asks to save data. |
| **3D engine** | three.js scene: sky dome shader, drifting cloud sprites, physical feather materials with sheen, flight paths (bezier entry and exit, hovering drift, banking from lateral acceleration), flap/glide control through `AnimationMixer.timeScale`. |
| **Atlas engine** | Search, habitat and trend filters, sorting, state view (joins `states.json` onto `soib.json`), BTO-style alert rule (red above 50% long-term fall, amber above 25%). |
| **Trend engine** | Parses EBD or My eBird Data files, applies filters, fits the trend model, bootstraps it and labels the result. Details below. |
| **Validation module** | Fits the trend model for every species with at least 50 records and a clear SoIB current trend, and reports how many agree in direction. |

### Presentation layer

| View | What the user sees |
|---|---|
| 3D sky and birds | The hero flight and one bird per species section; drag to turn the bird |
| Species stories + Compare | Six species with the SoIB yearly index chart, alert, plain-language summary, local names (Hindi, Kannada, Bengali), Karnataka trend and links |
| Range heat map | Canvas map of India: glow per 25 km cell, state borders, month slider with Play, year slider, hover details, top states, synthesised birdsong toggle |
| Atlas view | All 942 species, filterable by state, habitat and trend; a dialog with the yearly chart for any species; CSV copy |
| Explorer view | File input, simulated sample, filters, campus mode, yearly chart, four-step results table, validation table |

## Range heat map in detail

- **Data.** SoIB's range map table gives, for each species and 25 km cell, a seasonal status (year-round, winter, summer or passage) and a modelled occupancy (0–1). Cells are assigned to the state SoIB lists most often for them.
- **Months.** Each status gets a weight per month from an approximate Indian migration calendar (stored in `grid.json`); a cell's value is occupancy × weight. Play interpolates between months.
- **All birds.** Species richness per cell per month = the sum of every species' value; precomputed in the build.
- **Years.** For species with a SoIB yearly index, the year slider scales the map by √(index in that year ÷ index in 2025). SoIB has no year-by-year maps, so the spatial pattern stays the recent one; the page says so.
- **Drawing.** Values are written into a 130 × 135 pixel image (one pixel per cell), drawn twice on a canvas: blurred for the glow, then crisp. State borders are traced where neighbouring cells belong to different states.
- **Birdsong.** Short chirps, trills and whistles synthesised with the Web Audio API, very quiet, started only by a click; their density follows how much the current map shows. They are not recordings of any species.

## Trend engine in detail

1. **Filter.** Keep complete checklists. Optional effort filter: 3–360 minutes, up to 10 km, up to 10 observers, at most 20 km/h.
2. **Correct for list length.** Fit a binomial GLM with a complementary log-log link, as SoIB does:
   `cloglog P(reported) = β0 + β1·(year − 2020) + β2·log(list length)`.
   List length does not count the species being modelled (this removed a self-counting bias found during testing). Fitted by iteratively reweighted least squares (IRLS); annual change = `(exp(β1) − 1) × 100` %/yr, with a Wald 95% interval.
3. **Subsample.** Group checklists by 25 km grid cell, year and month; draw one checklist per group; refit. Repeat 100 times; report the median and the 2.5th–97.5th percentiles.
4. **Check and label.** Refit with each year left out in turn. Label with SoIB's current-trend thresholds (−2.7, −1.1, +0.9, +1.6 %/yr) applied to our interval; the rule for "Stable" is a simplification.

The explorer shows each step's result separately, so the effect of each correction is visible.

## Data flow for one analysis

```
user drops eBird file ─► FileReader ─► parse (in memory only)
        ─► species + region lists ─► user picks species, region, location, effort filter
        ─► steps 1–3 (fast) ─► render ─► step 4 bootstrap in chunks (progress bar) ─► render again
        ─► compare with SoIB current trend from soib.json ─► verdict
```

## Design decisions

| Decision | Why |
|---|---|
| Fully static, no backend | Free to host anywhere, nothing to maintain, and user files never leave the device |
| Build data offline from SoIB's repository | SoIB's own tables, so numbers match the published report; refreshing is a single script |
| Procedural 3D birds instead of downloaded models | No licensing issues; every bird is reproducible from code |
| Reporting frequency, not counts | Counts rise with birding effort; the checklist is the unit, as in SoIB |
| Nothing mapped finer than state level | Protects sensitive species, in line with eBird practice |

## Limits

- Reporting frequency is not population size, and trends from reporting rates can understate real change, especially for rarer species (Boersch-Supan et al. 2019).
- The in-browser model is simpler than SoIB's GLMM: there are no random effects for grid cells or observers.
- Very large EBD files (hundreds of MB) may be slow in a browser; filter the download by state first.

See also: [data flow diagrams](img/dfd/) (Level 0, Level 1 parts A and B, Level 2 of the trend process).
