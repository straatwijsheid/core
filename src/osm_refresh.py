"""The monthly OpenStreetMap refresh: download the Geofabrik extract of the Netherlands if it has changed, scan it, and record the new snapshots
(straatwijsheid#40).

  python src/osm_refresh.py            refresh if Geofabrik has a newer extract than ours (does nothing otherwise)
  python src/osm_refresh.py --check    only say whether a newer extract exists
  python src/osm_refresh.py --force    refresh even if the extract looks unchanged

Steps: HEAD the extract (Last-Modified, size) -> download to a .part file and check its size -> scan into extract.new/ -> swap it in for extract/ (a
failed scan leaves the old extract in place) -> `osm_etymology.py --fetch` and `osm_places.py --fetch` record dated snapshots and write the changes report
(build/output/OSM_CHANGES.md) -> delete the older extract file. It does not rebuild the map: what the changes mean for the answers is the next step
(straatwijsheid#36), run by hand. Extract files are never committed (`*.osm.pbf` is git-ignored in both repositories).
Geofabrik asks for no more than a daily download of a country; once a month is far below that."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

import requests

import config

URL = os.environ.get("OSM_EXTRACT_URL", "https://download.geofabrik.de/europe/netherlands-latest.osm.pbf")
DIR = config.RAW / "geofabrik"
UA = {"User-Agent": "street-etymology-research/0.1 (open-data research script)"}
STATE = config.OSM_EXTRACT_DIR / "REFRESH.json"


def remote() -> dict:
    r = requests.head(URL, headers=UA, allow_redirects=True, timeout=60)
    r.raise_for_status()
    return {"last_modified": r.headers.get("Last-Modified"), "bytes": int(r.headers["Content-Length"])}


def ours() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def newer(rem: dict, mine: dict) -> bool:
    return not mine or mine.get("last_modified") != rem["last_modified"] or mine.get("bytes") != rem["bytes"]


def download(rem: dict) -> Path:
    DIR.mkdir(parents=True, exist_ok=True)
    target = DIR / Path(URL).name
    part = target.with_suffix(target.suffix + ".part")
    with requests.get(URL, headers=UA, stream=True, timeout=120) as r:
        r.raise_for_status()
        with part.open("wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    if part.stat().st_size != rem["bytes"]:
        part.unlink()
        raise SystemExit(f"download incomplete: {part.name} is not {rem['bytes']:,} bytes")
    part.replace(target)
    return target


def refresh(force: bool = False, check: bool = False) -> int:
    import osm_etymology
    import osm_extract
    import osm_places

    rem, mine = remote(), ours()
    print(f"Geofabrik: {rem['last_modified']}, {rem['bytes']:,} bytes; ours: {mine.get('last_modified', 'nothing yet')}")
    if not (force or newer(rem, mine)):
        print("up to date: nothing to do")
        return 0
    if check:
        print("a newer extract exists (run without --check to refresh)")
        return 0
    pbf = download(rem)
    new, cur = config.OSM_EXTRACT_DIR.with_name(config.OSM_EXTRACT_DIR.name + ".new"), config.OSM_EXTRACT_DIR
    shutil.rmtree(new, ignore_errors=True)
    counts = osm_extract.write(pbf, new)
    old = cur.with_name(cur.name + ".old")
    shutil.rmtree(old, ignore_errors=True)
    if cur.exists():
        cur.rename(old)
    new.rename(cur)
    STATE.write_text(json.dumps({"last_modified": rem["last_modified"], "bytes": rem["bytes"], "file": pbf.name}, indent=1))
    shutil.rmtree(old, ignore_errors=True)
    print(f"scanned {pbf.name}: {counts['street']:,} named highway ways, {counts['etymology']:,} with etymology tags, {counts['place']:,} places")
    config.OSM_SOURCE = "extract"
    osm_etymology.fetch()
    osm_places.fetch()
    for other in DIR.glob("*.osm.pbf"):
        if other != pbf:
            other.unlink()
    print("\nOSM snapshots refreshed. Read build/output/OSM_CHANGES.md; re-applying the OSM rules and the street lists is the next step (straatwijsheid#36).")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    return refresh(force=a.force, check=a.check)


if __name__ == "__main__":
    sys.exit(main())
