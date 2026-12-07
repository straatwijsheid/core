# Tiles prototype (core#45)

A MapLibre page that reads one PMTiles archive instead of the per-gemeente scripts. It is a prototype: not wired into `build_map.py`, `package_map.py` or the release, and not the live map.

```bash
brew install tippecanoe pmtiles                      # once
.venv/bin/python src/tiles.py                        # build/tiles/map.pmtiles and registry.json, from build/output/data (run build_map.py first)
mkdir -p build/tiles/site && cp src/tiles_prototype/index.html build/tiles/registry.json build/tiles/map.pmtiles build/tiles/site/
# serve with HTTP range requests (python's http.server has none): any static server that supports them, for example
#   npx http-server build/tiles/site -p 8795
```

Open `index.html`; `?g=gm0772,gm0796` picks the gemeenten shown, `?tiles=URL&registry=URL` points at other files. The page loads MapLibre GL JS 6.21.0 and PMTiles 4.5.0 from jsDelivr.

What the prototype covers: streets (grey, or coloured by sub-group), buurt themes, a gemeente selection by filter (the whole country would be one file), layer switches by way class, hover tooltip and click popup with the same text as the Leaflet map, clicking a buurt of another gemeente adds it. Not covered: search, the gemeente tag card, touch behaviour, embed mode, review-sheet and contribution links, `?g=` handling of the live map's other address options.

The archive carries the properties the page uses today (`n t c s e d u b f l a w`, and `col` instead of the palette index `k`) plus `gm`. v0.25 data: 44,600 streets and 2,067 buurten in 37 MB.
