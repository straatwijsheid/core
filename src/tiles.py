"""Vector tiles for the MapLibre map (core#45): the build's street and buurt features turned into one PMTiles archive.

Layers: `streets` (one feature per street, from STREET_ZOOM up) and `buurten` (polygons, from BUURT_ZOOM up). Every feature carries `gm`, its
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
BUURT_ZOOM = 5       # nothing at all below this: the whole country on a narrow phone is just under zoom 6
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
                s.write(json.dumps({"type": "Feature", "tippecanoe": {"minzoom": STREET_ZOOM}, "id": n_streets, "properties": props, "geometry": feat["geometry"]},
                                   separators=(",", ":"), ensure_ascii=False) + "\n")
                n_streets += 1
    with open(out / "buurten.geojsonl", "w", encoding="utf-8") as b:
        for code in sorted(bfeats):
            for feat in bfeats[code]:
                props = dict(feat["properties"])
                props["gm"] = props.pop("g")
                b.write(json.dumps({"type": "Feature", "tippecanoe": {"minzoom": BUURT_ZOOM}, "properties": props, "geometry": feat["geometry"]},
                                   separators=(",", ":"), ensure_ascii=False) + "\n")
                n_buurten += 1
    return n_streets, n_buurten


def require_tools() -> None:
    missing = [t for t in ("tippecanoe", "pmtiles") if not shutil.which(t)]
    if missing:
        raise SystemExit(f"The MapLibre map needs {' and '.join(missing)}: brew install tippecanoe pmtiles")


ARCHIVE = "map.pmtiles"


def versioned(archive: Path) -> str:
    """The archive's address for the page: its fixed name plus its content hash as a query the host ignores. A new page gets a new
    address, so nothing cached for an older archive is reused; an old page (cached, or left open across a deploy) still finds a file,
    sees by its size that it is a different build and says so. (A hash in the file name instead left such pages with a 404 and an
    empty map.)"""
    return f"{archive.name}?v={hashlib.sha256(archive.read_bytes()).hexdigest()[:12]}"


def build(feats: dict, bfeats: dict, palette: list, to_dir: Path) -> Path:
    """Builds the archive into to_dir and returns its path."""
    require_tools()
    to_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        write_layers(feats, bfeats, palette, tmp)
        # each feature names its own lowest zoom (write_layers): tippecanoe ignores a "minzoom" given with the layer
        layer = lambda name: json.dumps({"file": str(tmp / f"{name}.geojsonl"), "layer": name})
        subprocess.run(["tippecanoe", "-o", str(tmp / "map.mbtiles"), "--force", "--quiet", "--no-tile-size-limit", "--no-feature-limit",
                        "--read-parallel", f"--minimum-zoom={BUURT_ZOOM}", f"--maximum-zoom={MAX_ZOOM}", "--simplification=4",
                        "-L", layer("streets"), "-L", layer("buurten")], check=True)
        subprocess.run(["pmtiles", "convert", str(tmp / "map.mbtiles"), str(tmp / "map.pmtiles")], check=True, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        out = to_dir / ARCHIVE
        shutil.move(tmp / "map.pmtiles", out)
    return out
