"""Vector tiles for the MapLibre map (core#45): the build's street and buurt features turned into one PMTiles archive.

Layers: `streets` (one feature per street, from STREET_ZOOM up) and `buurten` (polygons, z8 up). Every feature carries `gm`, its
gemeente id, so the page shows a selection by filtering; an identified street carries its colour (`col`) instead of the Leaflet
page's palette index (`k`); streets also have a numeric id. Needs tippecanoe and the pmtiles CLI (`brew install tippecanoe pmtiles`)."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

STREET_ZOOM = 11      # the archive holds no streets below this, so the page never lands further out
MAX_ZOOM = 15         # the page overzooms from here


def write_layers(feats: dict, bfeats: dict, palette: list, out: Path) -> tuple[int, int]:
    """Writes streets.geojsonl and buurten.geojsonl from build_features' result ({gemeente code: [features]}); the input is not changed."""
    out.mkdir(parents=True, exist_ok=True)
    n_streets = n_buurten = 0
    with open(out / "streets.geojsonl", "w", encoding="utf-8") as s:
        for code in sorted(feats):
            for feat in feats[code]:
                props = dict(feat["properties"], gm=code.lower())
                if "k" in props:
                    props["col"] = palette[props.pop("k")]
                s.write(json.dumps({"type": "Feature", "id": n_streets, "properties": props, "geometry": feat["geometry"]},
                                   separators=(",", ":"), ensure_ascii=False) + "\n")
                n_streets += 1
    with open(out / "buurten.geojsonl", "w", encoding="utf-8") as b:
        for code in sorted(bfeats):
            for feat in bfeats[code]:
                props = dict(feat["properties"])
                props["gm"] = props.pop("g")
                b.write(json.dumps({"type": "Feature", "properties": props, "geometry": feat["geometry"]},
                                   separators=(",", ":"), ensure_ascii=False) + "\n")
                n_buurten += 1
    return n_streets, n_buurten


def require_tools() -> None:
    missing = [t for t in ("tippecanoe", "pmtiles") if not shutil.which(t)]
    if missing:
        raise SystemExit(f"The MapLibre map needs {' and '.join(missing)}: brew install tippecanoe pmtiles")


def build(feats: dict, bfeats: dict, palette: list, to_dir: Path) -> Path:
    """Builds the archive into to_dir as map-<content hash>.pmtiles and returns its path. The name changes with the content: the host
    caches files for a while, and a page must never range-read a newer archive at an older one's offsets."""
    require_tools()
    to_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        write_layers(feats, bfeats, palette, tmp)
        layer = lambda name, minzoom: json.dumps({"file": str(tmp / f"{name}.geojsonl"), "layer": name, "minzoom": minzoom, "maxzoom": MAX_ZOOM})
        subprocess.run(["tippecanoe", "-o", str(tmp / "map.mbtiles"), "--force", "--quiet", "--no-tile-size-limit", "--no-feature-limit",
                        "--read-parallel", f"--maximum-zoom={MAX_ZOOM}", "--simplification=4",
                        "-L", layer("streets", STREET_ZOOM), "-L", layer("buurten", 8)], check=True)
        subprocess.run(["pmtiles", "convert", str(tmp / "map.mbtiles"), str(tmp / "map.pmtiles")], check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        digest = hashlib.sha256((tmp / "map.pmtiles").read_bytes()).hexdigest()[:12]
        out = to_dir / f"map-{digest}.pmtiles"
        shutil.move(tmp / "map.pmtiles", out)
    return out
