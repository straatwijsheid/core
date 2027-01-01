"""The map's build (core#45): the layer files, the page, staging marks and the range header; and the archive itself where
tippecanoe is installed."""
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import map_gl
import map_page
import serve
import stage_map
import tiles

grey = {"type": "Feature", "properties": {"n": "Dorpsstraat", "t": 5}, "geometry": {"type": "LineString", "coordinates": [[5.3, 51.3], [5.4, 51.4]]}}
coloured = {"type": "Feature", "properties": {"n": "Kerkstraat", "k": 1, "e": "X"}, "geometry": grey["geometry"]}
buurt = {"type": "Feature", "properties": {"n": "Centrum", "w": "W", "g": "gm0001"}, "geometry": {"type": "Polygon", "coordinates": [[[5, 51], [5, 52], [6, 52], [5, 51]]]}}
feats, bfeats = {"GM0002": [grey], "GM0001": [coloured, grey]}, {"GM0001": [buurt]}
with tempfile.TemporaryDirectory() as d:
    out = Path(d)
    assert tiles.write_layers(feats, bfeats, ["#000000", "#abcdef"], out) == (3, 1)
    rows = [json.loads(line) for line in (out / "streets.geojsonl").read_text().splitlines()]
    assert [r["id"] for r in rows] == [0, 1, 2]
    assert [r["properties"]["gm"] for r in rows] == ["gm0001", "gm0001", "gm0002"]       # gemeente code order, lower case ids
    assert rows[0]["properties"]["col"] == "#abcdef" and "k" not in rows[0]["properties"] and "col" not in rows[1]["properties"]
    b = json.loads((out / "buurten.geojsonl").read_text())["properties"]
    assert b["gm"] == "gm0001" and "g" not in b
    # the lowest zoom travels with each feature: given with the layer, tippecanoe ignores it and puts every street in every tile
    assert {r["tippecanoe"]["minzoom"] for r in rows} == {tiles.STREET_ZOOM}
    assert json.loads((out / "buurten.geojsonl").read_text())["tippecanoe"]["minzoom"] == tiles.BUURT_ZOOM
assert coloured["properties"]["k"] == 1 and "gm" not in coloured["properties"] and buurt["properties"]["g"] == "gm0001"   # the input is not changed

# and in a real archive: no street below STREET_ZOOM, nothing below BUURT_ZOOM (needs tippecanoe and pmtiles; CI has neither)
if shutil.which("tippecanoe") and shutil.which("pmtiles"):
    with tempfile.TemporaryDirectory() as d:
        archive = tiles.build({"GM0001": [grey]}, bfeats, [], Path(d))
        def layers_at(z):
            lon, lat = 5.35, 51.35
            n = 2 ** z
            xt, yt = int((lon + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
            got = subprocess.run(["tippecanoe-decode", str(archive), str(z), str(xt), str(yt)], capture_output=True, text=True).stdout.strip()
            return {layer["properties"]["layer"] for layer in json.loads(got)["features"]} if got else set()
        assert layers_at(tiles.STREET_ZOOM) == {"streets", "buurten"}, layers_at(tiles.STREET_ZOOM)
        assert layers_at(tiles.STREET_ZOOM - 1) == {"buurten"} and layers_at(tiles.BUURT_ZOOM) == {"buurten"}
        assert layers_at(tiles.BUURT_ZOOM - 1) == set()

# the archive keeps one name and the content hash goes in the query, so a stale or still-open page does not meet a 404
with tempfile.TemporaryDirectory() as d:
    a = Path(d) / tiles.ARCHIVE
    a.write_bytes(b"one")
    first = tiles.versioned(a)
    a.write_bytes(b"two")
    assert tiles.ARCHIVE == "map.pmtiles" and first.startswith("map.pmtiles?v=") and tiles.versioned(a) != first

# the page: every placeholder filled, nothing loaded from a CDN, a name cannot break out of the inline settings
registry = [{"id": "gm0001", "name": "</script><b>x", "streets": 2, "bounds": [[51.3, 5.3], [51.4, 5.4]], "rv": "x/REVIEW.md"}]
render = {"palette": [], "basis": {}, "tiers": {}, "gray": {}, "unresolved": "u", "sheetBase": "s", "formUrl": "https://example.org/"}
html = map_gl.page(registry, render, ["gm0001"], "tiles/map.pmtiles?v=abc", 1234, "data/search.json?v=def", "Built <today>.")
assert not re.findall(r"__[A-Z_]+__", html), re.findall(r"__[A-Z_]+__", html)
assert not re.findall(r'(?:src|href)="https://(?:cdn|unpkg|cdnjs)', html) and "jsdelivr" not in html
settings = html.split('<script type="application/json" id="sw-settings">')[1].split("</script>")[0]
s = json.loads(settings)
assert s["gemeenten"][0]["name"] == "</script><b>x" and s["archive"] == "tiles/map.pmtiles?v=abc" and s["archiveBytes"] == 1234 and s["streetZoom"] == tiles.STREET_ZOOM and s["search"] == "data/search.json?v=def"
assert "Built &lt;today&gt;." in html and 'id="sw-error"' in html
for name in ("maplibre-gl.mjs", "maplibre-gl-worker.mjs", "maplibre-gl.css", "pmtiles.js", "maplibre-gl.LICENSE.txt", "pmtiles.LICENSE.txt"):
    assert (map_gl.VENDOR / name).stat().st_size > 0, name

# everything the script looks up is in the page
for ident in set(re.findall(r'\$\("([a-z0-9-]+)"\)', (map_gl.TEMPLATES / "map.js").read_text())):
    assert f'id="{ident}"' in html, ident
# the search index, split: names to type against, and per gemeente where each one is, in the same order
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    index = {"s": [["A;straat", "gm0001", 1, 2, 3, 4, ""], ["Bpad", "gm0002", 5, 6, 7, 8, "p"], ["Cstraat", "gm0001", 9, 10, 11, 12, "c"]],
             "b": [["Wijk", "gm0002", 13, 14, 15, 16]]}
    address = map_gl.search_files(index, tmp / "out")
    names = {row[0]: row[1:] for row in json.loads((tmp / "out" / "search.json").read_text())}
    assert names["gm0001"][1:] == ["A;straat\nCstraat", "-c", ""] and names["gm0002"][1:] == ["Bpad", "p", "Wijk"], names
    places = {gid: json.loads((tmp / "out" / "search" / f"{gid}.json").read_text()) for gid in names}
    assert places["gm0001"] == {"s": [[1, 2, 3, 4], [9, 10, 11, 12]], "b": []} and places["gm0002"] == {"s": [[5, 6, 7, 8]], "b": [[13, 14, 15, 16]]}
    # both addresses change with their content
    assert re.fullmatch(r"data/search\.json\?v=[0-9a-f]{12}", address) and all(re.fullmatch(r"[0-9a-f]{12}", names[g][0]) for g in names)
    index["s"][0][2] = 99
    assert map_gl.search_files(index, tmp / "out") != address
    index["s"][0][0] = "two\nlines"
    try:
        map_gl.search_files(index, tmp / "out")
        raise AssertionError("a name with a line break was accepted")
    except SystemExit:
        pass
# "publish map" adds the analytics script before the first </body> (.github/workflows/pages.yml): there must be one, the page's own
assert html.count("</body>") == 1 and html.rstrip().endswith("</html>")
for needed in ('id="gm-q"', 'id="gm-results"', 'id="sw-home"'):
    assert needed in html, needed
# MapLibre writes the #zoom/lat/lon hash as soon as the map exists: whether the visitor brought one is read before that
script = (map_gl.TEMPLATES / "map.js").read_text()
assert script.count("location.hash") == 1 and script.index("location.hash") < script.index("new maplibregl.Map(")
for needed in ('class="gm-check"', 'class="ly-check"', 'id="sw-key"', 'class="sw-foot"', "function swPopup", "Zoom in to see streets"):
    assert needed in html, needed
assert "&lt;/script&gt;&lt;b&gt;x <span" in html and "<b>x <span" not in html      # a name in the list is text, not markup

# the archive is read past the browser's cache, and a request that fails on the network is made once more (needs node)
if shutil.which("node"):
    probe = (re.search(r"^async function readRange.*?^}", script, re.S | re.M).group(0) +
             # a status of 0 is a request that fails when sent, -1 one that fails while the answer is read
             'const run = async statuses => { const asked = []; globalThis.fetch = async (u, o) => { asked.push(o.cache); const s = statuses.shift();'
             '  if (s === 0) throw new TypeError("net"); return {status: s === -1 ? 206 : s, headers: {get: () => "bytes 0-1/9"},'
             '    arrayBuffer: async () => { if (s === -1) throw new TypeError("body"); return 1; }}; };'
             '  try { const r = await readRange("u", "bytes=0-1", {aborted: statuses.aborted}); return [r.status, asked.length, asked[0], r.total || 0]; }'
             '  catch (e) { return ["threw", asked.length, asked[0], 0]; } };'
             '(async () => { console.warn = () => {}; const out = [];'
             '  for (const s of [[206], [200], [0, 206], [-1, 206], [0, 0], Object.assign([0], {aborted: true})]) out.push(await run(s));'
             '  console.log(JSON.stringify(out)); })();')
    got = json.loads(subprocess.run(["node", "-e", probe], check=True, capture_output=True, text=True).stdout)
    assert got == [[206, 1, "no-store", 9], [200, 1, "no-store", 0], [206, 2, "no-store", 9], [206, 2, "no-store", 9],
                   ["threw", 2, "no-store", 0], ["threw", 1, "no-store", 0]], got

# the popup text (needs node, which CI has)
if shutil.which("node"):
    words = map_gl.strings({"tiers": {"1": "one", "5": "five"}, "basis": {"wikidata": "Wikidata match"}, "unresolved": "unknown"})
    probe = (map_page.template("i18n.js") + map_page.template("popup.js") +
             f'const I = swI18n({json.dumps(words)}, "en");'
             'const P = swPopup([{id:"gm0001",name:"Ergens",rv:"x/REVIEW.md"}], {sheetBase:"https://s/", formUrl:"https://f/"}, I);'
             'const named = {properties:{n:"A<straat",g:"gm0001",t:1,e:"X",d:"desc",c:"person",s:"writer",f:0.9,l:"high",b:"wikidata",u:"https://u/"}};'
             'const grey = {properties:{n:"B",g:"gm0001",t:5,a:"anchor"}};'
             'named.properties.d_nl = "omschrijving"; named.properties.e_nl = "Naam";'
             'const en = [P.tpl(named), P.tpl(named, true), P.tpl(grey)];'
             'I.lang = "fy";'
             'console.log(JSON.stringify([...en, P.tpl(named)]));')
    full, brief, unknown, frisian = json.loads(subprocess.run(["node", "-e", probe], check=True, capture_output=True, text=True).stdout)
    assert "A&lt;straat" in full and "Likely named after: <b>X</b>" in full and "[source]" in full and "Suggest a correction" in full
    assert "<a " not in brief and "Evidence tier 1: one" in brief                 # a tooltip has no links
    assert "https://s/x/REVIEW.md#anchor" in unknown and "unknown" in unknown
    # another language: its own words, and the Dutch description where there is no Frisian one
    assert "Nei alle gedachten ferneamd nei: <b>Naam</b> &mdash; omschrijving" in frisian and "persoan/writer" in frisian and "desc" not in frisian

# staging marks the page, and refuses a page it cannot mark
marked = stage_map.mark(html)
assert stage_map.NOINDEX in marked and "Pre-production." in marked and "Pre-production." not in html
try:
    stage_map.mark("<p>no head</p>")
    raise AssertionError("an unmarkable page was accepted")
except ValueError:
    pass

assert serve.parse_range("bytes=0-99", 1000) == (0, 99)
assert serve.parse_range("bytes=900-", 1000) == (900, 999)
assert serve.parse_range("bytes=-100", 1000) == (900, 999)
assert serve.parse_range("bytes=0-5000", 1000) == (0, 999)
for bad in (None, "bytes=-", "bytes=2000-", "bytes=5-1", "items=0-1"):
    assert serve.parse_range(bad, 1000) is None, bad
print("ok")
