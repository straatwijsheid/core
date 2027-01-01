# Data sources and licences

The code in this repository is MIT-licensed (see `LICENSE`). The data it processes and produces is not covered by that licence. This page is a practical summary for reusers, not legal advice.

## Sources

| Source | What we use | Licence | Obligation |
|---|---|---|---|
| OpenStreetMap | street names and geometries, `name:etymology` tags, nearby places, the map's basemap tiles | ODbL 1.0 | credit "© OpenStreetMap contributors"; derived databases stay under ODbL (see below) |
| CBS / PDOK | buurt and wijk boundaries, province and gemeente outlines (CBS Wijk- en buurtkaart via PDOK) | CC-BY 4.0 | credit CBS / PDOK |
| Gemeente Rotterdam, *Straatnamen dataset openbaar* ([street name database](https://rotterdam.maps.arcgis.com/apps/instant/basic/index.html?appid=1adc2c33f8ad42b78073c7ec3e81b8cb)) | who or what Rotterdam streets are named after: names, years and roles, summarised from its descriptions | CC-BY 4.0 | credit Gemeente Rotterdam |
| Gemeente Amsterdam, street register in the BAG ([*openbare ruimtes*](https://api.data.amsterdam.nl/v1/bag/openbareruimtes/)) | who or what Amsterdam streets are named after: the register's own Dutch descriptions, shortened, and our English translations | CC0 1.0 | none required; we credit Gemeente Amsterdam |
| Gemeente Leeuwarden, [street name register](https://www.leeuwarden.nl/wp-content/uploads/2025/07/Straatnamenregister.pdf) (PDF, updated to 15 June 2025) | who or what some Leeuwarden streets are named after: its explanations, summarised in Frisian or Dutch as the register gives them, and our translations | none stated on the register or the gemeente's disclaimer page (checked 1 January 2027) | credit Gemeente Leeuwarden |
| Haags Gemeentearchief, [*Haags straatnamenoverzicht*](https://haagsgemeentearchief.nl/bronnen-en-collecties/haags-straatnamenoverzicht) | who or what some streets in The Hague are named after: the database's own Dutch descriptions, shortened, and our English translations | none named for this database; the archive's [open data page](https://haagsgemeentearchief.nl/over-ons/open-data) describes its open data as free of rights and restrictions (read 1 January 2027) | credit Haags Gemeentearchief |
| Wikidata | items, labels, descriptions (street-name matching, items referenced by OSM etymology tags) | CC0 1.0 | none (credit appreciated) |

We use no Wikipedia text, Commons media or other CC-BY-SA material. Keep it that way: it would change the terms of everything below.

## Attribution line

The map footer carries this line, with the build date and the code, knowledge and OSM snapshot versions:

> Data © OpenStreetMap contributors (ODbL), CBS/PDOK (CC-BY 4.0), Wikidata (CC0).

A gemeente whose own data we use is added to it while that gemeente's streets or buurt colours are on screen: Gemeente Rotterdam (CC-BY 4.0), Gemeente Amsterdam (CC0), Gemeente Leeuwarden, Haags Gemeentearchief. The line ends with a link to this page.

Keep the line (or an equivalent) when you reuse a map, an export or a screenshot, with the credit of every gemeente whose data is in what you reuse.

## Reusing what we publish

| What | Licence | Reuse |
|---|---|---|
| Code (`straatwijsheid/core`) | MIT | any use; keep the copyright notice |
| Knowledge repository (`straatwijsheid/knowledge`): classifications, corrections, review answers, curated lists | CC-BY 4.0 | any use, including commercial, with credit as in its `ATTRIBUTION.md` |
| Maps, images and screenshots built from the data | produced work | credit "© OpenStreetMap contributors" and the other sources; no share-alike on the image itself |
| CSV/JSON street lists in the build outputs (`streets_classified.csv`, `streets_final.json`, `buurt_themes*`) | database combining our judgements with OSM-derived rows (street names, way classes, geometry) | treat as an ODbL derivative database: credit OSM contributors and, if you publish a database built from it, offer it under ODbL. Our own columns (category, subcategory, namesake, evidence tier) are CC-BY 4.0 on their own |
| Wikidata cache (`all_streets_wikidata.jsonl`, a release asset) | CC0 for the Wikidata content; our derived category and confidence fields are CC-BY 4.0 | free to reuse; mention "Contains data from Wikidata (CC0 1.0)" |

Rules of thumb: if you extract only our judgements (what a street is named after), CC-BY is enough. If you republish street names with geometry or other OSM data, ODbL applies to that database.

## Services we call

- Overpass API (OpenStreetMap data): we send a generic client name, with no personal details. Be polite with it and use a mirror for large runs (`overpass_url` in `config.local.toml`).
- Wikidata / Wikimedia APIs: polite pacing and a User-Agent. An optional contact address can be given in the git-ignored `config.local.toml` or the `WIKIDATA_CONTACT` environment variable; it is never written to a tracked file or an output.
- The map's basemap tiles come from OpenStreetMap's public tile server (`https://tile.openstreetmap.org`), used under its [tile usage policy](https://operations.osmfoundation.org/policies/tiles/): ordinary interactive viewing only (no prefetching, bulk download or offline copies), browser caching left on, the credit "© OpenStreetMap contributors" linked to the copyright page shown on the map, and the visitor's browser sending its own User-Agent and Referer. The server is best-effort and the policy may change or access be withdrawn; the tile URL is a setting (`tile_url`), so moving to another provider or to our own tiles needs no code change.

## Test fixture

The golden test fixture in `tests/fixture/` contains street *names* and our classifications with synthetic geometry; it holds no OpenStreetMap geometry.

## Personal data

The repositories hold no personal data about contributors beyond git commit metadata (author name and email). Namesakes in the data are overwhelmingly historical or public figures; contributors should not add private details about living private individuals to review sheets.

## Map libraries

The tiled map (core#45) ships **MapLibre GL JS** 6.21.0 (BSD-3-Clause) and **PMTiles** 4.5.0 (BSD-3-Clause), copied unchanged into `src/map_vendor/` with their licence files, which are published with the map.

## Fonts

The map uses **Overpass** (https://overpassfont.org), under the SIL Open Font License 1.1; the licence is in `src/map_design/fonts/OFL.txt` and is published with the map.
