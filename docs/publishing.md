# Publishing the map

The map is a static site. It is built on a machine that has the data (a full build needs hours of network access and is never run in CI), packaged, attached to a release, and deployed to GitHub Pages by a workflow.

```
pipeline.py rebuild  ->  package_map.py  ->  release asset  ->  "publish map" workflow  ->  GitHub Pages
```

## One-time setup

1. **Pages needs a public repository on a free plan.** Both repositories are public, so Pages is available. (GitHub Pages is not available for private repositories on the free plan.)
2. **Pages is enabled with GitHub Actions as the source** (Settings, Pages, Build and deployment). The site is at <https://maps.straatwijsheid.nl/> (custom domain, a CNAME to `straatwijsheid.github.io`; the github.io address redirects to it).
3. **Custom domain:** `maps.straatwijsheid.nl`, set under Settings, Pages, Custom domain, with a CNAME record to `straatwijsheid.github.io`. The map uses relative paths and works at the root of a domain as well as under `/straatwijsheid/`.

## Each publication

```bash
.venv/bin/python src/pipeline.py rebuild                # the map and its data in build/output/
.venv/bin/python src/package_map.py                     # build/dist/straatwijsheid-map.zip (and the unzipped site, build/dist/site/)
gh release download PREVIOUS_TAG --pattern KPIS.json.gz --output build/previous-KPIS.json.gz --clobber
.venv/bin/python src/kpis.py --compare build/previous-KPIS.json.gz --examples 5   # read this before releasing
.venv/bin/python src/audit.py score --list               # accuracy on the hand-checked sample, and judged answers that changed
gh release create v0.1 build/dist/straatwijsheid-map.zip --title "v0.1" --notes "..."     # or: gh release upload TAG build/dist/straatwijsheid-map.zip --clobber
gh workflow run "publish map" -f tag=v0.1               # empty tag: the latest release
.venv/bin/python src/review_sheet.py --export build/dist/review-inputs.json.gz   # what the review sheets are made from
gh release upload v0.1 build/dist/review-inputs.json.gz  # then run "regenerate sheets" in the knowledge repository (Actions) for the new sheets
```

The workflow downloads `straatwijsheid-map.zip` from the release, checks it contains `index.html` and `data/`, and deploys it. It also compares the package's build time (`PROVENANCE.json`) with the live site's and **refuses an older map**: re-running an old tag is a rollback, so it fails unless `allow_older` is set (`gh workflow run "publish map" -f tag=v0.20 -f allow_older=true`). To republish the current map, use its own tag or leave the tag empty. If the live site has no readable `PROVENANCE.json`, the check warns and goes on. The page reports where it came from in its footer (code commit, knowledge commit, OpenStreetMap snapshot dates).

To look at the packaged site before publishing: `python3 -m http.server --directory build/dist 8772` and open `http://localhost:8772/site/`.

Attach the measurements to the release too (`gh release upload TAG build/output/KPIS.json.gz`): the next release compares against them. The first release with them has nothing earlier to compare with.

## Release measurements

`src/kpis.py` prints a small fixed set of numbers about a build and, with `--compare`, what changed street by street since another release. It needs the build and no network. History lives in release assets, not in git.

| Measurement | What it tells you |
|---|---|
| Tier 1-5 shares, overall and per way class | how much evidence answers have. **Not** whether they are right |
| Identified streets with a named namesake | coverage |
| OpenStreetMap agreement (category, namesake) | correctness against tags others maintain, counting only answers that did **not** come from those tags |
| Name resolver on tagged streets, with and without Wikidata | how well a street's kind can be predicted when its own answer and tag are hidden |
| Changes since the previous release | streets added and removed, tiers up and down, categories, finer types (with the category unchanged) and namesakes changed, grouped by the new answer's source |

Read the limits with the numbers: tagged streets are mostly well-known names, so the agreement figures say little about obscure streets, where most doubtful answers are. A rule change that moves tiers or namesakes should be checked on examples (`--examples`), not judged by the shares alone. Correctness is measured on a fixed, hand-checked sample instead:

## Accuracy sample

`src/audit.py` keeps 200 streets, drawn once from those the map claims something about (tiers 1-4), with the groups most likely to be wrong sampled more heavily, plus an optional Eindhoven set reported separately. The sample and the sheets live in the knowledge repository under `audit/` (see its README). `audit.py score` gives the accuracy per group, an overall figure weighted back to the true share of each group, and lists judged answers that have changed since the sample was drawn: after a rule change, look first at the ones that were right. The sheets hide the evidence tier and source. The sample is never redrawn to suit a change; streets in it must not be corrected *because* they are in it without saying so, or the figure stops describing the rest of the map.

## The tiled map (staging only, core#45)

The map is moving from Leaflet to MapLibre with vector tiles. Until cutover the Leaflet map above is the live one; the tiled map is built only on request and goes only to staging, <https://maps-dev.straatwijsheid.nl> (repository `straatwijsheid/maps-dev`). It needs `brew install tippecanoe pmtiles`.

```bash
MAP_RENDERER=maplibre .venv/bin/python src/build_map.py      # also writes build/output/maplibre/
.venv/bin/python src/serve.py                                # preview at http://127.0.0.1:8772/ (range requests; it cannot be opened from disk)
MAP_RENDERER=maplibre .venv/bin/python src/package_map.py    # build/dist/straatwijsheid-map-maplibre.zip
.venv/bin/python src/stage_map.py                            # adds the pre-production banner and noindex; add --publish to deploy to staging
```

The package has its own name, so `publish map` (which takes `straatwijsheid-map.zip`) cannot put it on the live site. The tile archive keeps one file name and the page asks for it with its content hash as a query: the host caches files for a while, and a cached or still-open page must still find the file after a new deploy. The libraries are in the package (`assets/vendor/`), not loaded from a CDN. Visitors need a browser with WebGL2; others get a message.

## What is in the package

`index.html` (the map), `data/` (per-gemeente data, the buurt polygons and the search index, each as plain `.js` and pre-gzipped `.js.gz`; and `data/lookup/v1/`, the plain `.json` name lists the website's contribution form reads, see [map.md](map.md)), `assets/` (the Overpass fonts and their licence), `PROVENANCE.json`, `.nojekyll`. Not the CSVs or the reports: they are separate downloads.

## Before the map is public

- The basemap is OpenStreetMap's public tile server, used under its [tile usage policy](https://operations.osmfoundation.org/policies/tiles/); [NOTICE.md](../NOTICE.md) says how we meet it. The map must keep: the HTTPS tile URL, the visible credit "© OpenStreetMap contributors" linked to the copyright page, no prefetching or offline copies, and no restrictive referrer policy (browsers send their own User-Agent and Referer). The server is best-effort with no guarantee, and access can be withdrawn; if the site grows a real audience, switch provider or serve our own tiles by changing `tile_url` and `tile_attribution` (`config.local.toml` or `TILE_URL` / `TILE_ATTRIBUTION`), no code change.
- [NOTICE.md](../NOTICE.md) must be accurate.
