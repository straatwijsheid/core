"""Vector tiles for the map (core#45, prototype): the map's data files turned into one PMTiles archive.

  python src/tiles.py [--data build/output/data] [--out build/tiles] [--gemeenten gm0772,gm0796]

Reads what build_map.py wrote (data/gm*.js and data/buurten.js, so the tiles carry exactly the properties the page uses today), writes
newline-delimited GeoJSON per layer and runs tippecanoe and `pmtiles convert`. Layers: `streets` (one feature per street, z11 up) and
`buurten` (polygons, z8 up). Every feature carries `gm`, its gemeente id, so the page can show a selection by filtering; streets also carry
a numeric id (the order they are written in) for highlighting. Needs tippecanoe and the pmtiles CLI (`brew install tippecanoe pmtiles`).
Nothing here is wired into the build or the release yet."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import config
import gemeenten
from map_page import REVIEW_URL, UNRESOLVED_TEXT
from map_style import SOURCE_LABELS, subgroup_color
from tiers import TIER_NAMES


def load_js(path: Path):
    text = path.read_text(encoding="utf-8")
    return json.loads(text[text.index("{\"type\""):].rstrip().rstrip(";"))


def _lines(g):
    return g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]


def write_layers(data: Path, out: Path, only: set[str] | None):
    out.mkdir(parents=True, exist_ok=True)
    n_streets = n_buurten = 0
    reg = {}
    with open(out / "streets.geojsonl", "w", encoding="utf-8") as s:
        for f in sorted(data.glob("gm*.js")):
            gid = f.stem
            if only and gid not in only:
                continue
            for feat in load_js(f)["features"]:
                feat["properties"]["gm"] = gid
                pr = feat["properties"]
                if "k" in pr:                                  # identified: the colour itself, not an index into the page's palette
                    pr["col"] = subgroup_color(pr.get("c"), pr.get("s") or None)[1]
                    del pr["k"]
                xs = [x for line in _lines(feat["geometry"]) for x, _ in line]
                ys = [y for line in _lines(feat["geometry"]) for _, y in line]
                r = reg.setdefault(gid, [90, 180, -90, -180, 0])
                r[0], r[1], r[2], r[3], r[4] = min(r[0], min(ys)), min(r[1], min(xs)), max(r[2], max(ys)), max(r[3], max(xs)), r[4] + 1
                feat["id"] = n_streets
                n_streets += 1
                s.write(json.dumps(feat, separators=(",", ":"), ensure_ascii=False) + "\n")
    with open(out / "buurten.geojsonl", "w", encoding="utf-8") as b:
        for feat in load_js(data / "buurten.js")["features"]:
            if only and feat["properties"]["g"] not in only:
                continue
            feat["properties"]["gm"] = feat["properties"].pop("g")
            n_buurten += 1
            b.write(json.dumps(feat, separators=(",", ":"), ensure_ascii=False) + "\n")
    def _name(g):
        try:
            return gemeenten.name_of(g.upper())
        except KeyError:                 # a gemeente that is not in the registry (a test data set)
            return g
    names = {g: _name(g) for g in reg}
    (out / "registry.json").write_text(json.dumps({
        "gemeenten": [{"id": g, "name": names[g], "streets": r[4], "bounds": [[r[0], r[1]], [r[2], r[3]]]} for g, r in sorted(reg.items(), key=lambda kv: names[kv[0]])],
        "tiers": {str(k): v for k, v in TIER_NAMES.items()}, "basis": SOURCE_LABELS, "unresolved": UNRESOLVED_TEXT, "formUrl": REVIEW_URL},
        ensure_ascii=False, separators=(",", ":")))
    return n_streets, n_buurten


def build(out: Path):
    common = ["--force", "--no-tile-size-limit", "--no-feature-limit", "--read-parallel"]
    cmd = ["tippecanoe", "-o", str(out / "map.mbtiles"), *common, "--maximum-zoom=15", "--simplification=4",
           "-L", json.dumps({"file": str(out / "streets.geojsonl"), "layer": "streets", "minzoom": 11, "maxzoom": 15}),
           "-L", json.dumps({"file": str(out / "buurten.geojsonl"), "layer": "buurten", "minzoom": 8, "maxzoom": 15})]
    subprocess.run(cmd, check=True)
    subprocess.run(["pmtiles", "convert", str(out / "map.mbtiles"), str(out / "map.pmtiles")], check=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=str(config.OUTPUT / "data"))
    ap.add_argument("--out", default=str(config.BUILD_DIR / "tiles"))
    ap.add_argument("--gemeenten", help="comma-separated ids (default: all)")
    a = ap.parse_args(argv)
    only = set(a.gemeenten.split(",")) if a.gemeenten else None
    out = Path(a.out)
    s, b = write_layers(Path(a.data), out, only)
    print(f"{s:,} streets, {b:,} buurten")
    build(out)
    size = (out / "map.pmtiles").stat().st_size
    print(f"{out / 'map.pmtiles'}: {size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
