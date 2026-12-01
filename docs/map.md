# Map guide

`src/build_map.py` (with `map_data.py` for the data files, `map_page.py` and `map_templates/` for the page's markup, style and script, and `map_style.py` for colours and wording) builds an interactive Leaflet map (via folium) from the classified streets: `output/streets_map.html` plus one data file per gemeente under `output/data/`. It is a static site: no server code, just files.
Serve it with `python3 -m http.server --directory build/output 8765` and open `http://localhost:8765/streets_map.html`. Opened straight from disk it works too, but loads the larger uncompressed files (see [Data files](#data-files)).

## Look

The map uses the Straatwijsheid design tokens and the Overpass font, copied from the website repository into `src/map_design/` (refresh them with `python src/vendor_design.py <website checkout>`). Its stylesheet is `src/map_templates/map.css`. The controls, tooltips and popups follow the visitor's light or dark setting; the basemap does not change. Street, buurt and category colours are set in `map_style.py`.

## What you see

**Streets.** Each street is a line. A street whose namesake is **identified** (it has a specific label from a trusted source) is drawn in colour; every other street is a thin grey line. Colour is deliberately reserved for confirmed namesakes: a street that only
inherits a kind from its buurt's theme is grey, even though its category is known (see [method.md](method.md)). The colour is the category's hue (blue person, green place, orange thing/concept); a darker or lighter shade of it marks the sub-group
(for example arts, science or statesmen among persons; towns, castles or natural features among places; flora, fauna or crafts among things). The sub-groups are buckets of the finer subcategories, defined in `SUBGROUPS` in `map_style.py`.

**Buurt themes.** Neighbourhood polygons are tinted with their naming theme's colour and carry the theme as a tooltip. A buurt with no theme is an outline only; a tooltip says whether it was analysed and had no named streets, or has not been analysed yet. Clicking a buurt of a gemeente that is not shown adds that gemeente to the selection and loads its streets, without moving the view; the tooltip says so. That click only loads: once the gemeente is shown, clicking a themed buurt opens its popup.

**Tooltips and popups.** Hovering a street shows a short answer to "what is this named after, and how sure are we": the namesake and its description (shortened if long), category and subcategory, a confidence label (high, medium, low; not shown for an unconfirmed match), the basis
(Wikidata match, OpenStreetMap etymology tag, inferred from the neighbourhood theme...), and the evidence tier. Clicking opens the full text, including the `[source]` link where there is one. Tooltips are capped in width and wrap; they never include links, since a tooltip vanishes when the pointer moves.

**Help name it.** For a street at tier 3 to 5, and for an unconfirmed automatic match (where it asks "Is this right?"), the click popup invites the reader to contribute. If the gemeente's review sheet asks about the street, the link goes to that sheet, anchored to the street's buurt (or section); the map reads the published `REVIEW.md` when it is built, so a link never points at a street that is not there. Other tier 3 to 5 streets link to the contribution form.

**Suggest a correction.** Every street's click popup (not the hover tooltip) links to the [contribution form](https://straatwijsheid.nl/meedoen/) with the street and its gemeente filled in, so a visitor can report a mistake or an answer without a GitHub account. The link is `/meedoen/?gemeente=gm0772&gemeente_name=Eindhoven&street=Kerkstraat#sw-form`: the CBS id, the gemeente's name (the form's fallback if it cannot read its own lists) and the street. The form only fills its boxes; nothing is sent until the visitor presses Send. Where the popup already has a "Help name it" or "Is this right? Help check it" link to the form, that link carries the values and the extra one is left out. The page for the link is the `guide_url` setting (`src/config.py`).

**Evidence tiers** (1 identified with external evidence ... 5 not identified) are shown in each street's tooltip and explained in the legend. They are defined in `src/tiers.py`.

**Legend** (the *Legend* button): the three categories, grey for "no specific reference confirmed", a note on what colour means, the tiers, and a link to help name the unidentified streets. *Show detail* expands the sub-groups with their colours.

**Footer**: where the build came from: the code commit, the knowledge commit and the OpenStreetMap etymology snapshot date (from `output/PROVENANCE.json`), and the data attribution (OpenStreetMap contributors, CBS/PDOK, Wikidata; see [NOTICE.md](../NOTICE.md)).

## Controls

One layout at every screen size. On narrow screens the same controls move to where thumbs are: the card spans the top, Layers and Legend sit bottom right, and panels open as full-width sheets.

- **The card** (top left): the name (a link to straatwijsheid.nl), search, and a tag for each gemeente shown. A tag's ✕ removes that gemeente without moving the view. The three most recently added have tags; the rest are counted in *+N more*, which opens the list. *All N gemeenten* opens it too.
- **Search.** Type at least two letters to find a gemeente, a buurt or a street; results are grouped, and each shows its gemeente (names repeat). Picking one (click, or arrows and Enter) **adds** its gemeente to those shown and flies to the result. A street is highlighted and its popup opens;
  if its layer is switched off, it is switched on. Escape clears. The index loads the first time the box is used.
- **Adding from the map.** With a mouse, clicking a buurt of a gemeente that is not shown adds it. On touch, where there is no hover to say what a tap will do, a tap first opens a card with the buurt's name, gemeente and naming theme and a button that shows that gemeente's streets.
- **Gemeente list** (on request): checkboxes with street counts and a filter box. Ticking one loads its data and refits the view to the selection. *only* shows just that gemeente. Only the default gemeente is on at load (Eindhoven; setting `MAP_DEFAULT_GEMEENTE`).
- **Layers.** *Streets* (roads and pedestrian streets), *Paths* (footway, cycleway, track), *Roads under construction*, and *Buurt themes* (all gemeenten) are independent switches. A street belongs to one of the first three by its OpenStreetMap type (`way_class`), so switching
  Streets off leaves paths and roads under construction showing. All three are drawn the same way: coloured if identified, grey otherwise. Adding a gemeente from the map needs *Buurt themes* on; search and the list work without it.
- **Legend**: the categories, what colour means, the evidence tiers, the sub-groups, and the data credits. On wider screens a one-line colour key also stays at the bottom left.
- One panel is open at a time; Escape, *Done* / *Close* or a click on the map closes it. The map's own credit line stays visible under the phone sheets (the tile provider requires it).

## Address options

| Parameter | Effect |
|---|---|
| `?g=gm0772,gm0861` | open on these gemeenten (ids are the CBS codes in lower case; unknown ones are ignored) |
| `?embed=1` | for a page that shows the map in a frame: no provenance line (it is in the legend), an *Open full map* link that keeps the gemeenten shown, and the name opens straatwijsheid.nl in a new tab |

## Data files

The data is split so a visitor loads only what they look at:

| File | Holds | Loaded |
|---|---|---|
| `streets_map.html` | the map, the panel, the legend, the render settings (palette, basis labels, tier names) | always |
| `data/gm####.js` | one gemeente's streets as GeoJSON, named by CBS code (`gm0772` is Eindhoven) | the first time the gemeente is switched on |
| `data/buurten.js` | the buurt polygons of every gemeente, with themes | at start |
| `data/search.js` | name, gemeente and bounding box of every street and buurt | the first time the search box is used |
| `data/lookup/v1/gemeenten.json`, `data/lookup/v1/streets/gm####.json` | plain name lists for the website's contribution form (below); the map itself never loads them | by the form, on [straatwijsheid.nl/meedoen](https://straatwijsheid.nl/meedoen/) |

Each file is written twice: plain `.js` and a pre-gzipped `.js.gz` several times smaller. Over http(s) the page fetches the `.gz` and decompresses it in the browser (`DecompressionStream`); if that fails, or when the page is opened from disk, it falls
back to the plain script. The data files are `<script>` files rather than `fetch`ed JSON so the page also works from disk.

Coordinates are rounded to about a metre and lightly simplified, which is invisible on the map and keeps the files smaller. Properties use short keys (`n` name, `k` colour index, `e` entity, `c` category, `s` subcategory, `f` confidence, `l` confidence label,
`b` basis, `t` tier, `d` description, `u` source URL, `w` way class: `p` path, `c` under construction, `a` the anchor of the street in its gemeente's review sheet, set only when the sheet asks about it); they are set in `build_map.py`.

## Name lists for the contribution form

The form on straatwijsheid.nl lets a visitor pick a gemeente and then one of its streets. It reads two kinds of small static file from this site (cross-origin; GitHub Pages allows it), so it never downloads the search index or the map data:

- `data/lookup/v1/gemeenten.json`: `{"schema": 1, "gemeenten": [{"id": "gm0772", "name": "Eindhoven", "province": "Noord-Brabant", "historic": true}]}`, sorted by name; `historic` appears only on a gemeente that no longer exists.
- `data/lookup/v1/streets/gm0772.json`: `{"schema": 1, "id": "gm0772", "streets": ["..."]}`, that gemeente's street names, each once, sorted ignoring case and accents. The form loads only the gemeente a visitor picks.

Names only (no geometry, no answers), plain `.json` (Pages compresses them; there are no `.gz` copies), the same streets the map shows. On the 59 gemeenten built so far the list of gemeenten is under 1 KB compressed and a street list is about 3 KB (Eindhoven, the largest, about 17 KB).

This is a contract with another repository. A v1 file only ever **gains** fields; a change that removes or renames one goes in `v2/` and `v1/` stays until the website has moved. It does not depend on how the map's own data is delivered, so it should survive #45 as long as these paths keep being served, with cross-origin access. Written by `write_lookup` in `src/map_data.py` and tested in `tests/test_map_lookup.py`. The form accepts a name that is not in a list, so a missing street can still be reported, and it works if a list is missing: republishing an older release that has no `lookup/` is safe.

## Building and checking it

```bash
.venv/bin/python src/build_map.py       # or: pipeline.py rebuild
```

It reads `raw/streets.geojson`, `raw/buurten.geojson`, `enriched/streets_final.json` and `enriched/buurt_themes_full.json`, and writes the map, `data/` and `PROVENANCE.json` into `output/`. It rewrites `data/` completely, so removed gemeenten do not leave stale files.
`src/analyze.py` imports its colour grouping, so the clustering analysis and the map agree on the sub-groups.

## Limits

- A single page loads and draws one or a few gemeenten at a time; showing the whole country at once needs tiled data (issue #45).
- The search index is one file; it will need splitting as coverage grows (#52, #45). The contribution form's lists (`data/lookup/`) are already one file per gemeente.
- The basemap is the OpenStreetMap standard tile layer, used under its tile usage policy (see [NOTICE.md](../NOTICE.md)); the provider is the `tile_url` setting.
