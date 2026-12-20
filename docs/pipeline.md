# Pipeline guide

How a gemeente goes from nothing to a classified street list and a map. All commands run from the repository root with the project's virtualenv
(`.venv/bin/python`). Paths below are relative to the build directory (`build/`, see [Where things live](#where-things-live)) unless they start with `knowledge/`.

```
acquire  ->  wikidata  ->  reconcile  ->  themes  ->  reconcile  ->  rules (check / apply)  ->  analyze  ->  map  ->  CSVs
 OSM+PDOK     lookup        classify      buurt          again          override layers                    HTML       flat files
                            streets       themes
```

## OpenStreetMap comes from a Geofabrik extract (straatwijsheid#40)

Streets, etymology tags and named places are read from the Geofabrik extract of the Netherlands, not from Overpass queries: one download a month, no rate limits, the same for every gemeente. Overpass is still available (`osm_source = "overpass"`).

```bash
.venv/bin/python src/osm_refresh.py            # download the extract if Geofabrik has a newer one (about 1.4 GB), scan it (a few minutes), record the snapshots
.venv/bin/python src/osm_refresh.py --check    # only say whether a newer one exists
```

`osm_refresh.py` writes `build/raw/extract/` (streets, etymology-tagged ways, places and `META.json` with the extract's data timestamp), then runs `osm_etymology.py --fetch` and `osm_places.py --fetch`, which record dated snapshots and write `build/output/OSM_CHANGES.md`. It does not rebuild the map: what the changes mean for the answers is `osm_apply.py`. `python src/osm_extract.py scan FILE.osm.pbf` scans a file you have downloaded yourself. Etymology and places are kept for the gemeenten we have (their outlines plus about 2 km); the street list is cut to each gemeente's outline when it is acquired.

After a refresh, `python src/osm_apply.py` reports what the new snapshots would change in our answers (new OSM answers, stored answers the rule would give differently, streets that lost their OSM tag, tier changes) and writes `build/output/OSM_APPLY.md`; it writes nothing else. `python src/osm_apply.py --apply` also writes the `osm_etymology` and `osm_places` layers (refusing if answers would get worse or different), runs `rules/run.py --verify` and rebuilds; branching, committing and the pull requests stay with you. The first report after the switch from Overpass lists many "added" way changes outside our gemeenten (868 of 891): those are the first extract's 2 km margin, not edits.

Extract files (`*.osm.pbf`) are git-ignored in both repositories and never committed or published. On Noord-Brabant the extract agreed with Overpass on 99.9% of street names; the differences were OSM edits made between the two dates.

## The short version

```bash
.venv/bin/python src/pipeline.py bootstrap                # once: build directory, and the knowledge repository cloned into knowledge/
.venv/bin/python src/pipeline.py add Tilburg Breda        # new gemeenten, end to end (names or CBS codes; use the code when a name is shared, e.g. GM0373)
.venv/bin/python src/pipeline.py status                   # what is still missing at each stage
.venv/bin/python src/pipeline.py rebuild                  # after rules, overrides or knowledge changed
```

`add` runs stages 1 to 4 and 6 to 7 below; `rebuild` re-runs reconcile and the outputs (7), and with `--themes` the themes as well. Every stage is also a script you can run alone;
that is what to do when a stage fails or is long. A fresh checkout has no `build/` data: nothing is committed there, and everything in it can be recreated.

## The stages

| # | Stage | Command | Reads | Writes |
|---|---|---|---|---|
| 1 | acquire | `src/acquire.py <gemeente...>` | OpenStreetMap (Overpass), CBS buurten (PDOK), `knowledge/global/gemeenten*.json` | `raw/streets_gm####.geojson`, `raw/buurten_gm####.geojson`, then the combined `raw/streets.geojson`, `raw/buurten.geojson`; a dated snapshot entry in `raw/snapshots.json` |
| 2 | wikidata | `src/enrich_wikidata.py --missing` | the street names in `raw/streets.geojson` | `enriched/all_streets_wikidata.jsonl` (a cache: resumable, one record per name) |
| 3 | reconcile | `src/reconcile.py` | Wikidata cache, `raw/streets.geojson`, `enriched/buurt_themes_full.json`, the override layers in `knowledge/gemeenten/` | `enriched/streets_final.json` |
| 4 | themes | `src/themes.py` | `enriched/streets_final.json` | `enriched/buurt_themes_full.json` (themes for buurten that have none) |
| 5 | osm | `src/osm_etymology.py --refresh` | OpenStreetMap `name:etymology*` tags, Wikidata | `raw/osm_etymology_ways.json`, `enriched/osm_etymology.json`, `output/OSM_CHANGES.md` |
| 6 | rules | `src/rules/run.py --check` (or `--apply RULE`) | `streets_final.json`, knowledge lists | with `--apply`: `knowledge/gemeenten/<province>/<gemeente>/overrides/<rule>.json` |
| 7 | outputs | `src/analyze.py`, `src/build_map.py`, `src/export_csv.py` | `streets_final.json`, themes, `raw/*.geojson` | `output/wijk_theme_clustering.json`; `output/maplibre/` (the map: page, `tiles/map.pmtiles`, `data/`; needs tippecanoe and pmtiles), `output/PROVENANCE.json`; `output/streets_classified.csv`, `output/buurt_themes.csv` |

Notes per stage:

1. **acquire.** The street network is taken from the outline of the gemeente's own CBS buurten, so no geocoding is involved, and every named `highway=*` way inside counts
   (`src/osm_streets.py`; each street keeps its OSM type, and a `way_class` of street, path or planned). Gemeenten that are merged, renamed or have a long official name need an entry
   in `knowledge/global/gemeenten.json`. A gemeente is identified by its CBS code (`GM0855`); the first fetch adds it to `knowledge/global/gemeenten_index.json`.
   Already fetched gemeenten are skipped (`--force` refetches; `--supplement` adds streets an older fetch missed; `--list` shows what is in `raw/`).
2. **wikidata.** For the `unconfirmed_match` rule, then run `src/wikidata_candidates.py` (what else each verified name could mean; slow, about 7 seconds per name) and `src/rules/run.py --apply unconfirmed_match`. Looks up each distinct street name once (the name without the road word, "straat", "laan"...) and caches the answer, so a rerun only does what is missing. A run prints a status line about once a minute: how many of the new names are done, names per minute and the expected finishing time (for the lookups only).
3. **reconcile.** A confident Wikidata match is trusted; a weak one gives way to a strongly themed buurt; the override layers are applied on top. It is a pure function of its inputs and is cheap, so it is run
   again whenever something it reads changes.
4. **themes.** A buurt's theme is what its classified streets mostly are. Hand-written themes (the first 394) are never touched; `--rebuild` re-derives all derived ones.
5. **osm.** Not part of `pipeline.py add` by default: run it with `pipeline.py rebuild --refresh-osm` (or `add ... --refresh-osm`). It currently fetches all of Noord-Brabant in one go. It records a dated snapshot and a per-way
   change report (`output/OSM_CHANGES.md`) so a refresh shows what changed in OpenStreetMap.
6. **rules.** Rules add what Wikidata cannot (species, composers, saints, directional roads, titles...), each into its own override layer. `--check` only prints what each rule proposes and how that compares with the data now; `--apply RULE`
   writes that rule's layer and prints how the layer changed. See [src/rules/README.md](../src/rules/README.md). Rules that need human review stay a human step, which is why `pipeline.py add` only checks.
   For new gemeenten, finish with every enabled rule (`--apply` with no rule named): review what it would change, exclude what is wrong, apply with `--accept-effects`, rebuild, and run `rules/run.py --verify`, which must pass. A rule left out
   there stays pending, and `--verify` fails until it is applied or its proposals are excluded.
7. **outputs.** Analyse whether themes cluster by wijk, build the map, export the CSVs, print the evidence-tier counts. `output/PROVENANCE.json` records the code commit, the knowledge commit and the OSM snapshot dates the build came from.

## Order matters

- **A new gemeente needs reconcile, themes, reconcile.** The themes are derived from classified streets, and reconcile uses themes to settle weak Wikidata matches, so the first pass produces the streets and
  the second lets the new themes act. `pipeline.py add` does this; when running stages by hand, do it yourself: `reconcile.py`, `themes.py`, `reconcile.py`.
- **After `--apply RULE`, run reconcile again** (and then the outputs). Layers are read by reconcile; the map and CSVs only change after it.
- **Wikidata before reconcile.** Reconcile only classifies names that are in the Wikidata cache, so a street not looked up yet is missing from `streets_final.json` and shows as not yet analysed on the map; `pipeline.py status` shows how many names are still to do.
- **Knowledge first.** A change to anything under `knowledge/` (lists, corrections, exclusions) takes effect only through the rules (`--apply`) and reconcile; `pipeline.py rebuild` runs the reconcile and outputs, not `--apply`.
- **Rules are applied by name.** Regenerating every layer at once would change thousands of reviewed entries, so `--apply-rules RULE ...` always names the rules (see #24). Applying also refuses to write when a street would get a worse tier or a different answer; `--accept-effects` overrides it after you have read the list (#83).

## Network practicalities

- **Overpass** is often busy or refuses a busy IP. Acquire retries with growing pauses (`--retries`); a changed VPN endpoint has fixed a refusal. A different server can be set with `overpass_url` (below).
- **Wikidata** lookups are polite by default and faster when a contact is set: put it in `config.local.toml` (`wikidata_contact`, git-ignored) or in the `WIKIDATA_CONTACT` environment variable. It is sent in the User-Agent and is never
  written to a tracked file or an output. `pipeline.py add` stops at this stage if no contact is set and prints the command to run yourself; a long lookup is best run in your own shell, then continue with
  `pipeline.py rebuild --themes`. The README measures roughly 100 names a minute with a contact set.
- **PDOK** (CBS buurten) needs no key. See [NOTICE.md](../NOTICE.md) for the terms of every source.
- None of the unit tests need the network.

## Long lookups on a Raspberry Pi (or any small always-on machine)

The two stages that take hours, the street-name lookups (`enrich_wikidata.py`, about 100 names a minute) and the candidate lists (`wikidata_candidates.py`, about 7 s a name), need only a list of names and the internet.
`src/remote_lookup.py` runs just those, elsewhere, and writes the same JSONL cache files. A job is a folder `<build>/remote/JOB/` with `in/` (names) and `out/` (results).

```
Mac                                           Pi / VM
export JOB  ──(rsync or Azure blob)──►  in/streets.txt, in/candidates.txt
                                              run JOB     (retry + backoff, resumable)
merge JOB   ◄──(rsync or Azure blob)──  out/all_streets_wikidata.jsonl, out/wikidata_candidates.jsonl
```

**On the Mac** (first `python src/acquire.py Ede Barneveld`, so `streets.geojson` has the new gemeenten; then export instead of letting `pipeline.py add` run the slow wikidata stage; `add` afterwards skips acquire and finds the lookups cached):

```bash
.venv/bin/python src/remote_lookup.py export veluwe --gemeente Ede --gemeente Barneveld      # streets.txt: names the cache has not looked up
.venv/bin/python src/remote_lookup.py export veluwe --gemeente Ede --candidates              # candidates.txt too (only once the street lookups are merged and reconciled)
```

**Hand-off, rsync:** `rsync -av build/remote/veluwe/ pi:straatwijsheid/build/remote/veluwe/` and back with the `out/` folder the other way.

**Hand-off, Azure Storage (optional, no extra package):** create a storage account and a private container, then a SAS URL for the container with read, write, create and list rights and a short expiry
(portal: Container > Shared access tokens; it is a secret like a password). Put it on both machines in `STREETS_BLOB_SAS_URL` or `blob_sas_url` in the git-ignored `config.local.toml`. Never commit it, and never put it in a workflow file.
Then `export ... --upload` on the Mac, `run veluwe --download --sync-every 30` on the Pi (it also uploads its results every 30 minutes and at the end, so progress is safe and visible), and `merge veluwe --download` on the Mac.
Blobs are named `jobs/JOB/in/<file>` and `jobs/JOB/out/<file>`. A GitHub Action that needs the results can fetch them the same way: store the SAS URL as a repository secret, expose it as `STREETS_BLOB_SAS_URL`,
and run `python src/remote_lookup.py download JOB out` (needs `requests` only). No workflow does this yet: the deploy workflow takes a finished, packaged map from a release, and the caches are inputs of the build, not of the deploy.

**On the Pi:**

```bash
git clone https://github.com/straatwijsheid/core.git straatwijsheid && cd straatwijsheid
python3 -m venv .venv && .venv/bin/pip install requests          # all the lookup needs; not geopandas, osmium or the rest of requirements.txt
export WIKIDATA_CONTACT='...'          # or wikidata_contact in config.local.toml; the run refuses to start without one; never commit it
.venv/bin/python src/remote_lookup.py run veluwe                  # add --download / --sync-every 30 for the Azure route
```

Run it under `tmux`, or as a systemd service so it survives logouts and restarts itself after a reboot or a crash (a restart resumes, nothing is looked up twice). `/etc/systemd/system/straatwijsheid-lookup.service`
(use your own user and paths; the contact goes in a root-only file, not in the unit):

```ini
[Unit]
Description=Straatwijsheid Wikidata lookups
After=network-online.target
Wants=network-online.target

[Service]
User=pi
WorkingDirectory=/home/pi/straatwijsheid
EnvironmentFile=/etc/straatwijsheid.env
ExecStart=/home/pi/straatwijsheid/.venv/bin/python src/remote_lookup.py run veluwe --download --sync-every 30
Restart=on-failure
RestartSec=60

[Install]
WantedBy=multi-user.target
```

`/etc/straatwijsheid.env` (mode 600) holds `WIKIDATA_CONTACT=...` and, for Azure, `STREETS_BLOB_SAS_URL=...`. Follow it with `journalctl -fu straatwijsheid-lookup`; it prints progress, rate and ETA. Set `Restart=no` or stop it when the run is `Done`, since a finished job exits cleanly.

**Merging:** `merge JOB` appends to `build/enriched/all_streets_wikidata.jsonl` and `wikidata_candidates.jsonl` the rows the Mac does not have yet, and skips failed lookups (they are never written on the Pi; after the last retry the name is left out so the next run tries it again).
After that `pipeline.py add` and `wikidata_candidates.py` find the names cached ("Resuming: N/N already cached") and go straight on. Do not merge while a lookup on the Mac is appending to the same file.

**What the Pi needs:** Python 3.11 or newer (`config.py` uses `tomllib`) and `requests`. It does not need the 2.6 GB `build/` directory, the Geofabrik extract, the knowledge repository, geopandas, pyogrio, shapely or osmium: `remote_lookup.py run` imports none of them
(checked: after importing the lookup code no geopandas, pandas, numpy or shapely is loaded). Use 64-bit Raspberry Pi OS, which is based on Debian (Debian 13 "trixie" ships Python 3.13, Debian 12 "bookworm" 3.11, per the Debian release notes; both satisfy this; the Python version of a given Raspberry Pi OS image was not checked on a Pi).
Only the lookup side is needed, so the project's Python 3.14 and the aarch64 wheels for the geo libraries are not an issue for this job; running the whole pipeline on a Pi is a different matter and is untested.

**Tested:** the export, run, merge round trip with a mock lookup (including dropped connections, a name that never works, an interrupted run that resumes, and that the normal lookup reads the merged file as cached): `tests/test_remote_lookup.py`.
Four street names and two candidate lists were also fetched live from Wikidata on the Mac and merged. **Not tested:** any actual Raspberry Pi hardware or Raspberry Pi OS, the systemd unit above, and the Azure Storage calls (the REST requests follow the Put Blob / Get Blob API but no storage account was used).

## Where things live

`python src/config.py` prints where everything is and which settings are in effect. Lookup order for each setting: environment variable, then `config.local.toml` (copy `config.example.toml`), then the default.

| Setting | Default |
|---|---|
| build directory (`raw/ enriched/ output/ cache/ names/`, rebuildable, never committed) | `build/` |
| knowledge directory (the knowledge repository) | `knowledge/` |
| Wikidata contact | none |
| Overpass URL | `https://overpass-api.de/api/interpreter` |
| OSM source (`osm_source`: `overpass` or `extract`) and extract directory (`osm_extract_dir`) | `overpass`; `build/raw/extract/` |
| Basemap tile URL and credit (`tile_url`, `tile_attribution`) | OpenStreetMap's tile server |

`pipeline.py bootstrap` creates the build directory and clones the knowledge repository (`--no-clone` only checks it is there). Core refuses a knowledge checkout whose `schema_version` it does not read (`src/schema.py`).

## Outside `pipeline.py`

- `src/osm_places.py --fetch` fetches named OSM geographic features (places, water, woods...) into `raw/osm_places.json`; the `osm_places` rule uses it.
- `src/names/run.py --build` builds the name-level candidate table (`names/candidates.jsonl`); `--backtest`, `--show` and `--propose` inspect it. The `name_resolver` rule uses it.
- `src/osm_report.py`, `src/osm_fixes.py`, `src/wikidata_fixes.py` write reports (`output/reports/`): how well we agree with OpenStreetMap's etymology tags, and fixes worth making in OSM or Wikidata.
- `src/knowledge.py --check` checks every shard of the knowledge repository against the registry.
- Tests: `for t in tests/test_*.py; do .venv/bin/python $t | tail -1; done`.

## When something fails

| Symptom | Likely cause and fix |
|---|---|
| `Overpass unavailable` / HTTP 429, 502 | busy server: rerun (finished gemeenten are skipped), raise `--retries`, change IP, or use another `overpass_url` |
| `Stage wikidata needs a Wikidata contact` | set `WIKIDATA_CONTACT` or `wikidata_contact`, or run the lookup yourself as the message says |
| `Incompatible knowledge repository` | the knowledge checkout and the code disagree on `schema_version`: update the one the message names |
| `No knowledge at ...` | run `pipeline.py bootstrap`, or point `knowledge_dir` at a checkout |
| `names N gemeenten` | two gemeenten share the name (Bergen): pass the CBS code |
| `The MapLibre map needs tippecanoe and pmtiles` | `brew install tippecanoe pmtiles` (or `map_renderer = "leaflet"` for the old page, which needs neither) |
| a gemeente is missing from the map | `pipeline.py status` shows which stage has not run for it |
