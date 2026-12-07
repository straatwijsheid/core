"""tiles.write_layers: the data files become the layer files the tile build reads (core#45 prototype). Needs no tippecanoe."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import tiles

with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    data, out = d / "data", d / "out"
    data.mkdir()
    coloured = {"type": "Feature", "properties": {"n": "Kerkstraat", "k": 0, "e": "X", "c": "person", "s": "musician_composer", "t": 1},
                "geometry": {"type": "LineString", "coordinates": [[5.1, 51.1], [5.2, 51.2]]}}
    grey = {"type": "Feature", "properties": {"n": "Dorpsstraat", "t": 5}, "geometry": {"type": "MultiLineString", "coordinates": [[[5.3, 51.3], [5.4, 51.4]]]}}
    (data / "gm0001.js").write_text('(window.GM_DATA=window.GM_DATA||{})["gm0001"]=' + json.dumps({"type": "FeatureCollection", "features": [coloured, grey]}) + ";\n")
    (data / "gm0002.js").write_text('(window.GM_DATA=window.GM_DATA||{})["gm0002"]=' + json.dumps({"type": "FeatureCollection", "features": [grey]}) + ";\n")
    b = {"type": "Feature", "properties": {"n": "Centrum", "w": "W", "g": "gm0001", "t": "x", "c": "#fff"}, "geometry": {"type": "Polygon", "coordinates": [[[5, 51], [5, 52], [6, 52], [5, 51]]]}}
    (data / "buurten.js").write_text("window.GM_BUURTEN=" + json.dumps({"type": "FeatureCollection", "features": [b]}) + ";\n")

    s, n = tiles.write_layers(data, out, None)
    assert (s, n) == (3, 1), (s, n)
    rows = [json.loads(line) for line in (out / "streets.geojsonl").read_text().splitlines()]
    assert [r["id"] for r in rows] == [0, 1, 2]                                   # numeric ids, in writing order
    assert rows[0]["properties"]["gm"] == "gm0001" and rows[2]["properties"]["gm"] == "gm0002"
    assert "k" not in rows[0]["properties"] and rows[0]["properties"]["col"].startswith("#")   # the colour itself, not a palette index
    assert "col" not in rows[1]["properties"]                                      # grey streets carry none
    assert json.loads((out / "buurten.geojsonl").read_text())["properties"]["gm"] == "gm0001"
    reg = json.loads((out / "registry.json").read_text())
    g1 = [g for g in reg["gemeenten"] if g["id"] == "gm0001"][0]
    assert g1["streets"] == 2 and g1["bounds"] == [[51.1, 5.1], [51.4, 5.4]], g1

    s, n = tiles.write_layers(data, out, {"gm0002"})
    assert (s, n) == (1, 0)
print("ok")
