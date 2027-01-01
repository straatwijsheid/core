"""Read the OpenStreetMap data we use from a Geofabrik extract (.osm.pbf) instead of Overpass queries (straatwijsheid#40).

  python src/osm_extract.py scan netherlands-latest.osm.pbf [--out build/raw/extract]
  python src/osm_extract.py --help

One pass over the file yields three things, each in the shape the Overpass queries returned, so the readers downstream (`osm_streets`,
`osm_etymology`, `osm_places`) take them unchanged:

  streets.jsonl.gz     every `highway=*` way with a `name`: {"type","id","tags":{highway,name},"geometry":[{"lat","lon"},...]}  (osm_streets)
  etymology.json       the same ways when they carry an etymology or wikidata tag: tags (all), version, timestamp, changeset, center (osm_etymology)
  places.json          named places, water, heath, parks and reserves as osm_places writes them: {"name","kind","lat","lon","id"}

An extract is a snapshot (Geofabrik refreshes it daily; we refresh ours monthly), so it carries no query: the snapshot records the file name and
the extract's own timestamp instead. Contributor names are not kept."""
from __future__ import annotations

import argparse
import gzip
import heapq
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import config

ETYMOLOGY_KEYS = ("name:etymology:wikidata", "name:etymology", "name:etymology:wikipedia", "wikidata")
# osm_places.py's Overpass query: key -> accepted values
PLACE_RULES = {
    "place": {"city", "town", "village", "hamlet", "suburb", "neighbourhood", "locality", "isolated_dwelling", "farm", "square"},
    "natural": {"water", "heath", "wood", "scrub", "wetland", "bay", "grassland", "sand", "peninsula", "hill"},
    "waterway": {"river", "stream", "canal", "ditch", "brook", "drain"},
    "leisure": {"nature_reserve", "park"},
    "landuse": {"forest", "meadow"},
    "historic": {"castle", "manor", "ruins", "fort"},
}
PLACE_KEYS = tuple(PLACE_RULES) + ("boundary",)
KEYS = ("highway",) + ETYMOLOGY_KEYS + PLACE_KEYS


def place_kind(tags: dict) -> str | None:
    """`key=value` of the first place rule the tags satisfy (the order osm_places uses), else None. A named object only."""
    if "name" not in tags:
        return None
    for key in ("place", "natural", "waterway", "leisure", "landuse", "historic"):
        if tags.get(key) in PLACE_RULES[key]:
            return f"{key}={tags[key]}"
    if tags.get("boundary") == "protected_area":
        return "boundary=protected_area"
    return None


def is_street(tags: dict) -> bool:
    return "highway" in tags and "name" in tags


def has_etymology(tags: dict) -> bool:
    return is_street(tags) and any(k in tags for k in ETYMOLOGY_KEYS)


def _tags(o) -> dict:
    return {t.k: t.v for t in o.tags}


def _bbox_center(points) -> dict:
    lats, lons = [p[0] for p in points], [p[1] for p in points]
    return {"lat": (min(lats) + max(lats)) / 2, "lon": (min(lons) + max(lons)) / 2}


def _line_relations(path) -> dict:
    """Named relations that are not areas (a river or canal relation: Rhein, Dommel, Amer) and are of a place kind: id -> (tags, member way ids)."""
    import osmium
    out = {}
    fp = osmium.FileProcessor(str(path), osmium.osm.RELATION).with_filter(osmium.filter.KeyFilter(*PLACE_KEYS))
    for r in fp:
        tags = _tags(r)
        if tags.get("type") in ("multipolygon", "boundary"):
            continue                                   # an area: assembled by the area manager below
        kind = place_kind(tags)
        if kind:
            out[r.id] = (tags, kind, [m.ref for m in r.members if m.type == "w"])
    return out


def _way_boxes(path, ids: set) -> dict:
    import osmium
    boxes = {}
    for w in osmium.FileProcessor(str(path), osmium.osm.NODE | osmium.osm.WAY).with_locations().with_filter(osmium.filter.IdFilter(ids)):
        if not w.is_way():
            continue
        pts = [(n.lat, n.lon) for n in w.nodes if n.location.valid()]
        if pts:
            boxes[w.id] = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
    return boxes


def scan(path: str | Path, kinds=("street", "etymology", "place"), shard: tuple[int, int] = (0, 1)):
    """Yield (kind, element) for every object of interest: kind is 'street', 'etymology' or 'place' (a way can be two of them).
    Objects without any key we use are dropped inside osmium (C++), so Python only sees the few percent that matter.
    `kinds` limits what is yielded and `shard` = (k, n) takes only the ways whose id is k modulo n (write() shares the ways out that way).
    Without places only ways are read: assembling areas costs a second read and is needed for places alone."""
    import osmium
    from osmium.geom import WKBFactory
    import shapely

    wkb = WKBFactory()
    k, n_shards = shard
    want_street, want_etymology, want_place = ("street" in kinds), ("etymology" in kinds), ("place" in kinds)
    places_only = want_place and not (want_street or want_etymology)
    if want_place:
        lines = _line_relations(path)
        boxes = _way_boxes(path, {w for _, _, ws in lines.values() for w in ws})
        for rid, (tags, kind, ways) in lines.items():
            bs = [boxes[w] for w in ways if w in boxes]
            if bs:                                         # Overpass's centre of a relation: the middle of the box around its members
                yield "place", {"name": tags["name"], "kind": kind, "lat": round((min(b[0] for b in bs) + max(b[2] for b in bs)) / 2, 5),
                                "lon": round((min(b[1] for b in bs) + max(b[3] for b in bs)) / 2, 5), "id": f"r{rid}"}
        fp = (osmium.FileProcessor(str(path), osmium.osm.NODE | osmium.osm.WAY | osmium.osm.AREA).with_locations().with_areas()
              .with_filter(osmium.filter.KeyFilter(*KEYS)))
    else:                                                  # every street and etymology way has `highway` (is_street)
        fp = (osmium.FileProcessor(str(path), osmium.osm.NODE | osmium.osm.WAY).with_locations()
              .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)).with_filter(osmium.filter.KeyFilter("highway")))
    for o in fp:
        if o.is_area() and o.from_way():
            continue                                   # the way itself is handled as a way
        if n_shards > 1 and o.id % n_shards != k:
            continue
        if places_only and not ("name" in o.tags and any(key in o.tags for key in PLACE_KEYS)):
            continue        # millions of roads: rejected before their tags are copied (a tighter osmium filter would reorder the areas)
        tags = _tags(o)
        if not any(k in tags for k in KEYS):
            continue
        if o.is_node():
            kind = place_kind(tags)
            if want_place and kind and o.location.valid():
                yield "place", {"name": tags["name"], "kind": kind, "lat": round(o.location.lat, 5), "lon": round(o.location.lon, 5), "id": f"n{o.id}"}
            continue
        if o.is_way():
            street = want_street and is_street(tags)
            etymology = want_etymology and has_etymology(tags)
            kind = place_kind(tags) if want_place else None
            if not (street or etymology or kind):
                continue
            pts = [(n.lat, n.lon) for n in o.nodes if n.location.valid()]
            if len(pts) < 2:
                continue
            if street:
                yield "street", {"type": "way", "id": o.id, "tags": {"highway": tags["highway"], "name": tags["name"]},
                                 "geometry": [{"lat": a, "lon": b} for a, b in pts]}
            if etymology:
                yield "etymology", {"type": "way", "id": o.id, "timestamp": o.timestamp.strftime("%Y-%m-%dT%H:%M:%SZ"), "version": o.version,
                                    "changeset": o.changeset, "center": _bbox_center(pts), "tags": tags}
            if kind:
                c = _bbox_center(pts)
                yield "place", {"name": tags["name"], "kind": kind, "lat": round(c["lat"], 5), "lon": round(c["lon"], 5), "id": f"w{o.id}"}
            continue
        kind = place_kind(tags) if want_place else None  # a relation (multipolygon or boundary), seen as an area
        if kind:
            try:
                minx, miny, maxx, maxy = shapely.from_wkb(wkb.create_multipolygon(o)).bounds
            except RuntimeError:                       # an invalid area (a self-intersecting multipolygon): fall back to the box around its outer rings
                pts = [(n.lon, n.lat) for ring in o.outer_rings() for n in ring if n.location.valid()]
                if not pts:
                    continue
                minx, miny, maxx, maxy = min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)
            yield "place", {"name": tags["name"], "kind": kind, "lat": round((miny + maxy) / 2, 5), "lon": round((minx + maxx) / 2, 5), "id": f"r{o.orig_id()}"}


META = "META.json"


def meta(path: str | Path) -> dict:
    """What identifies an extract: file name, size, and the timestamp its data was current at (from the file header)."""
    import osmium
    path = Path(path)
    with osmium.io.Reader(str(path), osmium.osm.osm_entity_bits.NOTHING) as r:
        header = r.header()
        stamp = header.get("osmosis_replication_timestamp") or header.get("timestamp") or None
    return {"file": path.name, "bytes": path.stat().st_size, "data_timestamp": stamp, "source": "Geofabrik extract"}


def extract_dir() -> Path:
    return config.OSM_EXTRACT_DIR


def _need(name: str) -> Path:
    p = extract_dir() / name
    if not p.exists():
        raise SystemExit(f"osm_source is 'extract' but {config.rel(p)} does not exist: run  python src/osm_extract.py scan <file>.osm.pbf")
    return p


def describe() -> str:
    m = json.loads(_need(META).read_text())
    return f"Geofabrik extract {m['file']} (data of {m['data_timestamp'] or 'unknown date'})"


def load_streets():
    """Every named highway way of the extract, in the Overpass shape."""
    with gzip.open(_need("streets.jsonl.gz"), "rt", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def region():
    """Where we work: the outlines of the gemeenten fetched so far (build/raw/buurten_*.geojson), buffered by about 2 km so that features just
    across a border still count. None when nothing is fetched yet (then everything is kept). An extract covers the whole country; a snapshot,
    and the changes report built from it, should cover only the gemeenten we classify."""
    import geopandas as gpd
    from shapely.prepared import prep
    files = sorted(config.RAW.glob("buurten_*.geojson"))
    if not files:
        return None
    shapes = [gpd.read_file(f).to_crs("EPSG:4326").geometry.union_all() for f in files]
    from shapely.ops import unary_union
    return prep(unary_union(shapes).buffer(0.02))


def load_etymology(in_region: bool = True) -> list[dict]:
    ways = json.loads(_need("etymology.json").read_text())
    reg = region() if in_region else None
    if reg is None:
        return ways
    from shapely.geometry import Point
    return [w for w in ways if reg.contains(Point(w["center"]["lon"], w["center"]["lat"]))]


def load_places(in_region: bool = True) -> list[dict]:
    places = json.loads(_need("places.json").read_text())
    reg = region() if in_region else None
    if reg is None:
        return places
    from shapely.geometry import Point
    return [p for p in places if reg.contains(Point(p["lon"], p["lat"]))]


MAX_JOBS = 2           # way-reading processes (one more reads the places). Each reads the whole file and holds every node's location, and the places
                       # process sets the pace: on a 10-core Mac 2 took 110 s and 7 GB in all, 4 took 120 s and 13 GB, one process 404 s
GZIP_LEVEL = 6         # level 9 takes over three times as long for a file 3% smaller


def default_jobs() -> int:
    return max(1, min(MAX_JOBS, (os.cpu_count() or 2) - 1))


def _line(el: dict) -> str:
    return json.dumps(el, ensure_ascii=False, separators=(",", ":")) + "\n"


def _scan_ways(path: str, part: str, shard: tuple[int, int]) -> list[dict]:
    """Worker: one share of the ways. Streets go to `part` as `id<TAB>json` lines; the etymology ways are returned."""
    etymology = []
    with open(part, "w", encoding="utf-8") as f:
        for kind, el in scan(path, ("street", "etymology"), shard):
            if kind == "street":
                f.write(f"{el['id']}\t{_line(el)}")
            else:
                etymology.append(el)
    return etymology


def _scan_places(path: str) -> list[dict]:
    """Worker: the places, all in one process so that they keep the order of a single scan."""
    return [el for _, el in scan(path, ("place",))]


def _write_parallel(path: Path, out: Path, jobs: int) -> tuple[int, list, list]:
    """(number of streets written, etymology ways, places). The way shares are merged by id, which is the order of a sorted extract
    (Geofabrik's are), so the files hold what a single scan writes."""
    parts = [out / f"streets.{k}.part" for k in range(jobs)]
    try:
        with ProcessPoolExecutor(jobs + 1, mp_context=get_context("spawn")) as pool:
            places = pool.submit(_scan_places, str(path))
            ways = [pool.submit(_scan_ways, str(path), str(p), (k, jobs)) for k, p in enumerate(parts)]
            etymology = sorted((el for w in ways for el in w.result()), key=lambda el: el["id"])
            places = places.result()
        files = [p.open(encoding="utf-8") for p in parts]
        try:
            n = 0
            with gzip.open(out / "streets.jsonl.gz", "wt", encoding="utf-8", compresslevel=GZIP_LEVEL) as streets:
                for line in heapq.merge(*files, key=lambda line: int(line[:line.index("\t")])):
                    streets.write(line[line.index("\t") + 1:])
                    n += 1
        finally:
            for f in files:
                f.close()
    finally:
        for p in parts:
            p.unlink(missing_ok=True)
    return n, etymology, places


def write(path: str | Path, out: str | Path, jobs: int | None = None) -> dict:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    jobs = default_jobs() if jobs is None else jobs
    if jobs > 1:
        n_streets, etymology, places = _write_parallel(Path(path), out, jobs)
    else:
        n_streets, etymology, places = 0, [], []
        with gzip.open(out / "streets.jsonl.gz", "wt", encoding="utf-8", compresslevel=GZIP_LEVEL) as streets:
            for kind, el in scan(path):
                if kind == "street":
                    streets.write(_line(el))
                    n_streets += 1
                elif kind == "etymology":
                    etymology.append(el)
                else:
                    places.append(el)
    counts = {"street": n_streets, "etymology": len(etymology), "place": len(places)}
    (out / "etymology.json").write_text(json.dumps(etymology, ensure_ascii=False))
    (out / "places.json").write_text(json.dumps(places, ensure_ascii=False))
    (out / META).write_text(json.dumps({**meta(path), **{"ways": counts["street"], "etymology_ways": counts["etymology"], "places": counts["place"]}}, indent=1))
    return counts


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["scan"])
    ap.add_argument("pbf")
    ap.add_argument("--out", default=str(config.RAW / "extract"))
    ap.add_argument("--jobs", type=int, default=default_jobs(), help="processes reading the ways (default: %(default)s here; 1: everything in one process)")
    a = ap.parse_args(argv)
    counts = write(a.pbf, a.out, a.jobs)
    print(f"{a.pbf}: {counts['street']:,} named highway ways, {counts['etymology']:,} with etymology tags, {counts['place']:,} places -> {config.rel(Path(a.out))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
