# Map guide

`src/build_map.py` (with `map_data.py` for the features and data files, `map_gl.py` and `tiles.py` for the page and its tiles, `map_page.py` and `map_templates/` for the page's markup, style and script, and `map_style.py` for colours and wording) builds the map from the classified streets into `output/maplibre/`. It is a static site: no server code, just files. The streets and buurten are vector tiles in one PMTiles file, drawn by MapLibre GL JS.
Look at it locally with `python src/serve.py` and open `http://127.0.0.1:8772/`. The page reads the tile file with range requests, so it needs a web server that answers them (that one, or GitHub Pages) and cannot be opened from disk; Python's `http.server` does not do range requests. Building it needs `tippecanoe` and `pmtiles` (`brew install tippecanoe pmtiles`).

**Browsers.** The map needs WebGL2, which every current browser has; on one without it (or with it switched off) the page says so instead of showing an empty map. Tried on Safari (macOS and iOS) and Edge (iOS).

## Look

The map uses the Straatwijsheid design tokens and the Overpass font, copied from the website repository into `src/map_design/` (refresh them with `python src/vendor_design.py <website checkout>`). Its stylesheet is `src/map_templates/map.css`. The controls, tooltips and popups follow the visitor's light or dark setting; the basemap does not change. Street, buurt and category colours are set in `map_style.py`. The popup and tooltip text is one script, `src/map_templates/popup.js`.

## What you see

**Streets.** Each street is a line, drawn from zoom 11 (about a neighbourhood). Further out there are no streets: a *Zoom in to see streets* button says so and takes the view to zoom 11. It stays on screen while a panel is open.

Each street is a line. A street whose namesake is **identified** (it has a specific label from a trusted source) is drawn in colour; every other street is a thin grey line. Colour is deliberately reserved for confirmed namesakes: a street that only
inherits a kind from its buurt's theme is grey, even though its category is known (see [method.md](method.md)). The colour is the category's hue (blue person, green place, orange thing/concept); a darker or lighter shade of it marks the sub-group
(for example arts, science or statesmen among persons; towns, castles or natural features among places; flora, fauna or crafts among things). The sub-groups are buckets of the finer subcategories, defined in `SUBGROUPS` in `map_style.py`.

**Buurt themes.** Neighbourhood polygons (from zoom 5, so the whole country shows on a phone) are tinted with their naming theme's colour and carry the theme as a tooltip. A buurt with no theme is an outline only; a tooltip says whether it was analysed and had no named streets, or has not been analysed yet. Clicking a buurt of a gemeente that is not shown adds that gemeente to the selection and loads its streets, without moving the view; the tooltip says so. That click only loads: once the gemeente is shown, clicking a themed buurt opens its popup.

**Tooltips and popups.** Hovering a street shows a short answer to "what is this named after, and how sure are we": the namesake and its description (shortened if long), category and subcategory, a confidence label (high, medium, low; not shown for an unconfirmed match), the basis
(Wikidata match, OpenStreetMap etymology tag, inferred from the neighbourhood theme...), and the evidence tier. Clicking opens the full text, including the `[source]` link where there is one. Tooltips are capped in width and wrap; they never include links, since a tooltip vanishes when the pointer moves.

**Why.** Where a reviewer decided the street in `corrections.json`, the click popup shows their reason under the answer (also for a street that ends up with no namesake). Addresses in it are links, and a long reason scrolls. Other notes are the pipeline's bookkeeping and are not shown.

**Help name it.** For a street at tier 3 to 5, and for an unconfirmed automatic match (where it asks "Is this right?"), the click popup invites the reader to contribute. If the gemeente's review sheet asks about the street, the link goes to that sheet, anchored to the street's buurt (or section); the map reads the published `REVIEW.md` when it is built, so a link never points at a street that is not there. Other tier 3 to 5 streets link to the contribution form.

**Suggest a correction.** Every street's click popup (not the hover tooltip) links to the [contribution form](https://straatwijsheid.nl/meedoen/) with the street and its gemeente filled in, so a visitor can report a mistake or an answer without a GitHub account. The link is `/meedoen/?gemeente=gm0772&gemeente_name=Eindhoven&street=Kerkstraat#sw-form`: the CBS id, the gemeente's name (the form's fallback if it cannot read its own lists) and the street. The form only fills its boxes; nothing is sent until the visitor presses Send. Where the popup already has a "Help name it" or "Is this right? Help check it" link to the form, that link carries the values and the extra one is left out. The page for the link is the `guide_url` setting (`src/config.py`).

**Evidence tiers** (1 identified with external evidence ... 5 not identified) are shown in each street's tooltip and explained in the legend. They are defined in `src/tiers.py`.

**Legend** (the *Legend* button): the three categories, grey for "no specific reference confirmed", a note on what colour means, the tiers, and a link to help name the unidentified streets. *Show detail* expands the sub-groups with their colours.

**Footer**: where the build came from: the code commit, the knowledge commit and the OpenStreetMap etymology snapshot date (from `output/PROVENANCE.json`), and the data attribution (OpenStreetMap contributors, CBS/PDOK, Wikidata), with a link to all sources ([NOTICE.md](../NOTICE.md)). A gemeente whose own data we use (`map_data.GEMEENTE_CREDITS`) is credited only while its streets or buurt colours are on screen; the build stops if a gemeente uses such data without a credit listed.

## Controls

One layout at every screen size. On narrow screens the same controls move to where thumbs are: the card spans the top, Layers and Legend sit bottom right, and panels open as full-width sheets.

- **The card** (top left): the name (a link to straatwijsheid.nl), search, and a tag for each gemeente shown. A tag's ✕ removes that gemeente without moving the view. The three most recently added have tags; the rest are counted in *+N more*, which opens the list. *All N gemeenten* opens it too.
- **Search.** Type at least two letters to find a gemeente, a buurt or a street; names match anywhere in the word, prefixes first, shorter names first. Results are grouped, and each shows its gemeente (names repeat). Picking one (click, or arrows and Enter) **adds** its gemeente to those shown and flies to the result, never further out than zoom 11. A street is highlighted in yellow and its popup opens;
  if its layer is switched off, it is switched on. Escape clears. The names load the first time the box is used; where a result is loads when it is picked (see [Data files](#data-files)).
- **Adding from the map.** With a mouse, clicking a buurt of a gemeente that is not shown adds it. On touch, where there is no hover to say what a tap will do, a tap first opens a card with the buurt's name, gemeente and naming theme and a button that shows that gemeente's streets.
- **Gemeente list** (on request): checkboxes with street counts and a filter box. Ticking one shows its streets and refits the view to the selection. *only* shows just that gemeente. Only the default gemeente is on at load (Eindhoven; setting `MAP_DEFAULT_GEMEENTE`).
- **Layers.** *Streets* (roads and pedestrian streets), *Paths* (footway, cycleway, track), *Roads under construction*, and *Buurt themes* (all gemeenten) are independent switches. A street belongs to one of the first three by its OpenStreetMap type (`way_class`), so switching
  Streets off leaves paths and roads under construction showing. All three are drawn the same way: coloured if identified, grey otherwise. Adding a gemeente from the map needs *Buurt themes* on; search and the list work without it.
- **Legend**: the categories, what colour means, the evidence tiers, the sub-groups, and the data credits. On wider screens a one-line colour key also stays at the bottom left.
- One panel is open at a time; Escape, *Done* / *Close* or a click on the map closes it. The map's own credit line stays visible under the phone sheets (the tile provider requires it).

## Address options

| Parameter | Effect |
|---|---|
| `?g=gm0772,gm0861` | open on these gemeenten (ids are the CBS codes in lower case; unknown ones are ignored) |
| `?lang=nl` | the language, `en`, `nl` or `fy`; without it the visitor's saved choice, then the browser's preference, then English. With `?embed=1` the map hides its own selector, for a framing page that has one; that page switches the language without a reload by posting `{type: "sw-lang", lang: "nl"}` to the frame |
| `?embed=1` | for a page that shows the map in a frame: no provenance line (it is in the legend), an *Open full map* link that keeps the gemeenten shown, and the name opens straatwijsheid.nl in a new tab |
| `#zoom/lat/lon` | the view (MapLibre writes it as the map moves, so a link keeps the place); with `?g=` the gemeenten are shown at that view instead of being fitted |

## Data files

The map is a few files, and a visitor loads only what they look at:

| File | Holds | Loaded |
|---|---|---|
| `index.html` | the page, its script and style, the render settings (palette, basis labels, tier names) and the gemeente list; about 0.2 MB | always |
| `tiles/map.pmtiles` | every street (from zoom 11) and every buurt (from zoom 5) as vector tiles; the page reads the few ranges of it that the view needs. 27 MB for 59 gemeenten | as the view moves |
| `data/search.json` | one entry per gemeente: its street names, their way classes and its buurt names. 0.7 MB (0.24 MB compressed) for 59 gemeenten | the first time the search box is used |
| `data/search/gm####.json` | where each of that gemeente's streets and buurten is (south, west, north, east), in the order of the names | when a search result in that gemeente is picked |
| `data/lookup/v1/gemeenten.json`, `data/lookup/v1/streets/gm####.json` | plain name lists for the website's contribution form (below); the map itself never loads them | by the form, on [straatwijsheid.nl/meedoen](https://straatwijsheid.nl/meedoen/) |
| `data/stats/v1/gemeenten.json` | street counts per gemeente, way class and evidence tier, and text counts per language (below); the map itself never loads it | by the website's statistics pages, when the site is built |
| `assets/` | MapLibre GL JS and PMTiles at pinned versions (not from a CDN), the Overpass font | with the page |

The tile file's address carries its content hash (`map.pmtiles?v=...`), and so do the search files, so a page that is still open after a new deploy still finds the file it was built with. The file is read with `cache: "no-store"` and its size is checked against the build's, because GitHub Pages can answer a range request with the whole file after a redeploy. A request that fails on the network is made once more.

Every street is a tile feature with short property keys (`n` name, `col` colour, `e` entity, `c` category, `s` subcategory, `f` confidence, `l` confidence label, `b` basis (the source, or `rule` for an answer a rule derived), `t` tier, `d` description, `u` source URL, `r` a reviewer's reason, `w` way class: `p` path, `c` under construction, `a` the anchor of the street in its gemeente's review sheet, set only when the sheet asks about it, `gm` the gemeente); they are set in `map_data.py` (`col` and `gm` in `tiles.py`). Coordinates are rounded and lightly simplified by tippecanoe, which is invisible on the map. The zoom limits are set per feature in `tiles.py`: tippecanoe ignores a limit given on a layer, which until phase 5 of the port put every street in every tile down to zoom 0.

## Name lists for the contribution form

The form on straatwijsheid.nl lets a visitor pick a gemeente and then one of its streets. It reads two kinds of small static file from this site (cross-origin; GitHub Pages allows it), so it never downloads the search index or the map data:

- `data/lookup/v1/gemeenten.json`: `{"schema": 1, "gemeenten": [{"id": "gm0772", "name": "Eindhoven", "province": "Noord-Brabant", "historic": true}]}`, sorted by name; `historic` appears only on a gemeente that no longer exists.
- `data/lookup/v1/streets/gm0772.json`: `{"schema": 1, "id": "gm0772", "streets": ["..."]}`, that gemeente's street names, each once, sorted ignoring case and accents. The form loads only the gemeente a visitor picks.

Names only (no geometry, no answers), plain `.json` (Pages compresses them; there are no `.gz` copies), the same streets the map shows. On the 59 gemeenten built so far the list of gemeenten is under 1 KB compressed and a street list is about 3 KB (Eindhoven, the largest, about 17 KB).

This is a contract with another repository. A v1 file only ever **gains** fields; a change that removes or renames one goes in `v2/` and `v1/` stays until the website has moved. It does not depend on how the map's own data is delivered: it survived the move to tiles because these paths are still served, with cross-origin access. Written by `write_lookup` in `src/map_data.py` and tested in `tests/test_map_lookup.py`. The form accepts a name that is not in a list, so a missing street can still be reported, and it works if a list is missing: republishing an older release that has no `lookup/` is safe.

## Counts for the statistics pages

The website's statistics pages (website#30) are built from one file, `data/stats/v1/gemeenten.json`:

```json
{"schema": 1, "generated_at": "2026-12-31T08:13:32Z", "code": {"commit": "…", "dirty": false}, "knowledge": {"commit": "…", "dirty": false},
 "gemeenten": [{"id": "gm0772", "name": "Eindhoven", "province": "Noord-Brabant",
                "tiers": {"street": [0, 0, 0, 0, 0], "path": [0, 0, 0, 0, 0], "planned": [0, 0, 0, 0, 0]},
                "texts": {"street_descriptions": {"en": 0, "nl": 0, "fy": 0}, "buurt_themes": {"en": 0, "nl": 0, "fy": 0}}}],
 "distinct_descriptions": {"all": {"en": 0, "nl": 0}, "fryslan": {"en": 0, "fy": 0}}}
```

The five numbers are the streets at evidence tier 1 to 5. A gemeente in the map is listed even when none of its streets is identified. There are counts only, no shares and no province totals: the website adds them up. The file carries the date and commits of its build, and is attached to each release, so a later progress-over-time view can read the old ones.

`texts` says how much long-form text exists per language: descriptions of identified streets (tiers 1 and 2), and themes of the buurten on the map. Only a text that exists in that language counts, not the fallback the map shows. `distinct_descriptions` counts each different English description once, which is what a translator has to write; `fryslan` covers that province only, the one where Frisian is expected (the website shows Frisian nowhere else).

Like the name lists, this is a contract with another repository: a v1 file only ever gains fields. Written by `write_stats` in `src/map_data.py` and tested in `tests/test_map_lookup.py`.

## Adding a data credit

OpenStreetMap, CBS/PDOK and Wikidata are always in the footer. A gemeente whose own data we use is added only while its streets or buurt colours are on screen. To add one:

1. **Check the terms** of the dataset: its licence and the credit it asks for.
2. **Knowledge repository:** give the entries `"source": "gemeente_data"` and a `source_url`, and describe the dataset, its terms and what we took from it in `ATTRIBUTION.md`.
3. **The map:** add the gemeente's code and credit text to `GEMEENTE_CREDITS` in [map_data.py](../src/map_data.py), for example `"GM0599": "Gemeente Rotterdam (CC-BY 4.0)"`. The build stops if a street with `gemeente_data` belongs to a gemeente that is not listed.
4. **The written lists**, which nothing checks:
   - [NOTICE.md](../NOTICE.md): a row in the source table, and the name in the "Attribution line" section
   - [README.md](../README.md): the licence paragraph
   - `NOTES` in [stage_map.py](../src/stage_map.py)
   - the `gemeente_data` text in [dictionary.py](../src/dictionary.py), then `python src/dictionary.py --write`
5. **Check it:** build the map, and see that the credit appears over that gemeente and goes away elsewhere.

What this does not cover:

- **Other kinds of source** (a province, a local history society): only `gemeente_data` is recognised, so these need new code.
- **Data other than street answers:** the build looks only at streets' `source`. A gemeente from which we take only something else, such as its buurt themes, gets no credit and no warning. Rotterdam's themes are covered because its streets use its data too.

## Building and checking it

```bash
.venv/bin/python src/build_map.py       # or: pipeline.py rebuild
.venv/bin/python src/serve.py           # http://127.0.0.1:8772/
```

It reads `raw/streets.geojson`, `raw/buurten.geojson`, `enriched/streets_final.json` and `enriched/buurt_themes_full.json`, and writes the site into `output/maplibre/` and `PROVENANCE.json` into `output/`. It rewrites `maplibre/` completely, so removed gemeenten do not leave stale files.
`src/analyze.py` imports its colour grouping, so the clustering analysis and the map agree on the sub-groups. `tests/test_tiles.py` checks the page, the search files and, where tippecanoe and pmtiles are installed, the zoom limits in a real archive. [publishing.md](publishing.md) covers staging and publishing.

## Limits

- Below zoom 11 there are no streets, only the buurt themes. Showing every street of the country at once is not the point of the map, and a tile with every street would be too heavy for a phone.
- Tested at national size with synthetic data (354 gemeenten, 267,600 streets): a 162 MB tile file, no tile larger than 240 kB, search names 1.4 MB compressed. Real data has more distinct names than that test, so the real figures will differ somewhat.
- The map needs WebGL2 and a web server with range requests (see above); it cannot be opened from disk.
- The basemap is the OpenStreetMap standard tile layer, used under its tile usage policy (see [NOTICE.md](../NOTICE.md)); the provider is the `tile_url` setting.
