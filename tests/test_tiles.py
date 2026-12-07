"""The tiled map's build (core#45) as far as it needs no tippecanoe: the layer files, the page, staging marks and the range header."""
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import map_gl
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
assert coloured["properties"]["k"] == 1 and "gm" not in coloured["properties"] and buurt["properties"]["g"] == "gm0001"   # the input is not changed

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
html = map_gl.page(registry, render, ["gm0001"], "tiles/map.pmtiles?v=abc", 1234, "Built <today>.")
assert not re.findall(r"__[A-Z_]+__", html), re.findall(r"__[A-Z_]+__", html)
assert not re.findall(r'(?:src|href)="https://(?:cdn|unpkg|cdnjs)', html) and "jsdelivr" not in html
settings = html.split('<script type="application/json" id="sw-settings">')[1].split("</script>")[0]
s = json.loads(settings)
assert s["gemeenten"][0]["name"] == "</script><b>x" and s["archive"] == "tiles/map.pmtiles?v=abc" and s["archiveBytes"] == 1234 and s["streetZoom"] == tiles.STREET_ZOOM
assert "Built &lt;today&gt;." in html and 'id="sw-error"' in html
for name in ("maplibre-gl.mjs", "maplibre-gl-worker.mjs", "maplibre-gl.css", "pmtiles.js", "maplibre-gl.LICENSE.txt", "pmtiles.LICENSE.txt"):
    assert (map_gl.VENDOR / name).stat().st_size > 0, name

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
