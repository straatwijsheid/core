"""osm_extract: a tiny .osm.pbf built here is read into the shapes Overpass returned (straatwijsheid#40)."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import osmium           # noqa: E402
import osm_extract as X  # noqa: E402


def build(path):
    with osmium.SimpleWriter(str(path)) as w:
        for i, (lat, lon) in enumerate([(51.0, 5.0), (51.0, 5.01), (51.01, 5.01), (51.01, 5.0)], start=1):
            w.add_node(osmium.osm.mutable.Node(id=i, location=(lon, lat), tags={}))
        w.add_node(osmium.osm.mutable.Node(id=10, location=(5.005, 51.005), tags={"name": "Zwartven", "place": "hamlet"}))
        w.add_way(osmium.osm.mutable.Way(id=100, nodes=[1, 2], tags={"highway": "residential", "name": "Dorpsstraat"}, version=3, changeset=7, timestamp="2026-11-01T10:00:00Z"))
        w.add_way(osmium.osm.mutable.Way(id=101, nodes=[2, 3], tags={"highway": "track", "name": "Beukenlaan", "name:etymology:wikidata": "Q1"}, version=2, changeset=8, timestamp="2026-11-02T10:00:00Z"))
        w.add_way(osmium.osm.mutable.Way(id=102, nodes=[3, 4], tags={"highway": "track"}))                      # unnamed: not a street
        w.add_way(osmium.osm.mutable.Way(id=103, nodes=[1, 2, 3, 4, 1], tags={"natural": "water", "name": "De Plas"}))   # a closed way: a place
        w.add_relation(osmium.osm.mutable.Relation(id=200, members=[("w", 100, ""), ("w", 101, "")], tags={"type": "waterway", "waterway": "river", "name": "De Rivier"}))


def test_streets_etymology_and_places_come_out_in_the_overpass_shapes():
    with tempfile.TemporaryDirectory() as d:
        pbf = Path(d) / "t.osm.pbf"
        build(pbf)
        got = {"street": [], "etymology": [], "place": []}
        for kind, el in X.scan(pbf):
            got[kind].append(el)
    streets = {e["tags"]["name"]: e for e in got["street"]}
    assert set(streets) == {"Dorpsstraat", "Beukenlaan"}
    assert streets["Dorpsstraat"]["geometry"] == [{"lat": 51.0, "lon": 5.0}, {"lat": 51.0, "lon": 5.01}]
    assert streets["Beukenlaan"]["tags"] == {"highway": "track", "name": "Beukenlaan"}
    [ety] = got["etymology"]
    assert ety["id"] == 101 and ety["version"] == 2 and ety["timestamp"] == "2026-11-02T10:00:00Z" and ety["tags"]["name:etymology:wikidata"] == "Q1"
    assert abs(ety["center"]["lat"] - 51.005) < 1e-9 and abs(ety["center"]["lon"] - 5.01) < 1e-9
    places = {p["name"]: p for p in got["place"]}
    assert places["Zwartven"]["kind"] == "place=hamlet" and places["Zwartven"]["id"] == "n10"
    assert places["De Plas"]["kind"] == "natural=water" and places["De Plas"]["id"] == "w103"
    assert places["De Rivier"]["id"] == "r200" and places["De Rivier"]["kind"] == "waterway=river"      # a line relation: the middle of its members' box
    assert abs(places["De Rivier"]["lat"] - 51.005) < 1e-6 and abs(places["De Rivier"]["lon"] - 5.005) < 1e-6


def test_a_scan_shared_between_processes_writes_the_same_files():
    import gzip
    with tempfile.TemporaryDirectory() as d:
        pbf, one, many = Path(d) / "t.osm.pbf", Path(d) / "one", Path(d) / "many"
        build(pbf)
        assert X.write(pbf, one, jobs=1) == X.write(pbf, many, jobs=3)
        for name in ("etymology.json", "places.json", "META.json"):
            assert (one / name).read_text() == (many / name).read_text(), name
        read = lambda out: gzip.open(out / "streets.jsonl.gz", "rt").read()
        assert read(one) == read(many) and read(one).count("\n") == 2
        assert sorted(p.name for p in many.iterdir()) == sorted(p.name for p in one.iterdir())      # no part files left behind


def test_the_kind_rules_match_the_overpass_query():
    assert X.place_kind({"name": "x", "natural": "wood"}) == "natural=wood"
    assert X.place_kind({"natural": "wood"}) is None                      # unnamed
    assert X.place_kind({"name": "x", "natural": "cliff"}) is None
    assert X.place_kind({"name": "x", "boundary": "protected_area"}) == "boundary=protected_area"
    assert X.has_etymology({"highway": "residential", "name": "a", "wikidata": "Q5"}) and not X.has_etymology({"name": "a", "wikidata": "Q5"})


def test_the_readers_take_their_data_from_the_extract_when_asked():
    import config
    import osm_streets
    with tempfile.TemporaryDirectory() as d:
        pbf, out = Path(d) / "t.osm.pbf", Path(d) / "extract"
        build(pbf)
        X.write(pbf, out)
        old = config.OSM_SOURCE, config.OSM_EXTRACT_DIR, osm_streets._EXTRACT
        config.OSM_SOURCE, config.OSM_EXTRACT_DIR, osm_streets._EXTRACT = "extract", out, None
        try:
            assert {w["tags"]["name"] for w in osm_streets.fetch_ways((50.9, 4.9, 51.1, 5.1))} == {"Dorpsstraat", "Beukenlaan"}
            assert osm_streets.fetch_ways((52.0, 4.9, 52.1, 5.1)) == []                      # a box without streets
            assert X.describe().startswith("Geofabrik extract t.osm.pbf")
            assert [e["id"] for e in X.load_etymology(in_region=False)] == [101] and {p["name"] for p in X.load_places(in_region=False)} == {"Zwartven", "De Plas", "De Rivier"}
        finally:
            config.OSM_SOURCE, config.OSM_EXTRACT_DIR, osm_streets._EXTRACT = old


def test_snapshots_cover_only_the_gemeenten_we_have():
    import config
    import geopandas as gpd
    from shapely.geometry import box
    els = [{"id": 1, "center": {"lat": 51.005, "lon": 5.005}}, {"id": 2, "center": {"lat": 52.5, "lon": 6.5}}]
    with tempfile.TemporaryDirectory() as d:
        old_raw, old_dir = config.RAW, config.OSM_EXTRACT_DIR
        config.RAW, config.OSM_EXTRACT_DIR = Path(d), Path(d) / "extract"
        try:
            config.OSM_EXTRACT_DIR.mkdir()
            (config.OSM_EXTRACT_DIR / "etymology.json").write_text(__import__("json").dumps(els))
            assert [e["id"] for e in X.load_etymology()] == [1, 2]                              # nothing fetched yet: keep everything
            gpd.GeoDataFrame(geometry=[box(5.0, 51.0, 5.01, 51.01)], crs="EPSG:4326").to_file(Path(d) / "buurten_gm0001.geojson", driver="GeoJSON")
            assert [e["id"] for e in X.load_etymology()] == [1]                                 # only what lies in (or just beside) our gemeenten
        finally:
            config.RAW, config.OSM_EXTRACT_DIR = old_raw, old_dir


def test_a_newer_extract_is_noticed_by_date_or_size():
    import osm_refresh as R
    rem = {"last_modified": "Sun, 06 Dec 2026 00:06:05 GMT", "bytes": 100}
    assert R.newer(rem, {})                                                           # nothing downloaded yet
    assert not R.newer(rem, dict(rem))
    assert R.newer(rem, {**rem, "last_modified": "Sat, 05 Dec 2026 00:06:05 GMT"}) and R.newer(rem, {**rem, "bytes": 99})


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
    print("ok")
