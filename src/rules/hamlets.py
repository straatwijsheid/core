"""Streets that carry a hamlet's name (buurtschap): one answer with one wording for all of them.

A street whose name is a mapped OpenStreetMap `place=hamlet`, alone or followed by a road word, within 1 km of any point of the road, is
read as `place / local name` of that hamlet, tier 2, source `osm_place`. Policy (decided 2026-12-01, from form submission knowledge#40,
Midbuulweg): this replaces other readings of the name too (a bird or tree in the hamlet's name, a far-away place, an automatic match),
because many a buurtschap shares its name with its street. It is a reading, not a documented naming: no source says which came first.

It also replaces an automatic tier-1 Wikidata match with the same name: such a match can be a namesake village at the other end of the
country (Hedel, Vijfhuizen, Lies). Only the layers above it win: the street's own OpenStreetMap etymology tag and reviewed corrections. `osm_places` still covers other same-named features
(neighbourhoods, streams, lakes, parks) and only fills in weak answers.

Data: build/raw/osm_places.json and build/raw/streets.geojson."""
from __future__ import annotations

import collections
import json
import re

import config

from .base import Context, Override
from .osm_places import RAW, _norm

RULE = "hamlet_names"
KIND = "place=hamlet"
MAX_M = 1000
CONFIDENCE = 0.75
# What may follow the hamlet's name. Narrower than base.ROAD_SUFFIXES on purpose: akker, veld, kamp, hoek, hoeve and the like are names
# of fields and farms, so 'Winkelakker' does not carry the name of the hamlet Winkel.
ROAD_WORDS = ("straatje", "straat", "laan", "weg", "plein", "pad", "hofje", "hof", "dreef", "singel", "kade", "dijk", "plantsoen", "steeg",
              "baan", "boulevard", "ring", "wal")
ARTICLE = re.compile(r"^(De|Het|'t|Den)\s+")
PATTERN_URL = "https://nl.wikipedia.org/wiki/Buurtschap"
DESCRIPTION = "buurtschap (hamlet) at or near this street (OpenStreetMap place=hamlet)"


def name_forms(street: str) -> list[str]:
    """The names a street can carry: its own (with and without article) and the same without one closing road word."""
    forms = []
    for name in (street, ARTICLE.sub("", street)):
        forms.append(name)
        for word in ROAD_WORDS:
            if name.lower().endswith(word) and len(name) - len(word) >= 3:
                forms.append(name[:-len(word)].rstrip(" -"))
                break
    return list(dict.fromkeys(f for f in map(_norm, forms) if f))


def matches(streets: list[tuple], features: list[dict]) -> dict:
    """{(gemeente_code, street): (metres, feature, streets carrying that hamlet's name)}, the nearest hamlet winning.
    `streets` is [((gemeente_code, street), geometry)] and a feature has x, y in the same metric coordinates."""
    from shapely.geometry import Point
    by_name = collections.defaultdict(list)
    for key, geometry in streets:
        for form in name_forms(key[1]):
            by_name[form].append((key, geometry))
    best: dict = {}
    for f in features:
        if f["kind"] != KIND:
            continue
        point = Point(f["x"], f["y"])
        near = {key: d for key, geometry in by_name.get(_norm(f["name"]), ()) if (d := geometry.distance(point)) <= MAX_M}
        for key, d in near.items():
            if key not in best or d < best[key][0]:
                best[key] = (d, f, len(near))
    return best


def _load(features: list[dict] | None = None):
    import geopandas as gpd
    from shapely.geometry import Point
    g = gpd.read_file(config.RAW / "streets.geojson")[["gemeente_code", "name", "geometry"]].to_crs(28992)
    streets = [((gem, name), geometry) for gem, name, geometry in zip(g["gemeente_code"], g["name"], g.geometry)]
    features = [f for f in (features if features is not None else json.loads(RAW.read_text())) if f["kind"] == KIND]
    points = gpd.GeoSeries([Point(f["lon"], f["lat"]) for f in features], crs=4326).to_crs(28992)
    return streets, [dict(f, x=p.x, y=p.y) for f, p in zip(features, points)]


def notes_for(row: dict, name: str, metres: float, shared: int) -> str:
    text = [f"Same-named OpenStreetMap hamlet '{name}' {round(metres)} m from the street; read as named after it.",
            f"Dutch Wikipedia's general article on the buurtschap ({PATTERN_URL}, section Adres) says that many a buurtschap shares its name "
            "with its (only) street; it cites no source for that and says nothing about this one."]
    if shared > 1:
        text.append(f"{shared} streets within 1 km carry this name.")
    if _norm(name).endswith(ROAD_WORDS):
        text.append("The hamlet's name itself ends in a road word, so it may take its name from a road.")
    text.append(f"No source checked states that this street is named for {name}, and which of the two was named first is not known.")
    old = row.get("entity_label")
    if old and _norm(old) != _norm(name):
        text.append(f"Replaces another reading of the name: {row['category']} '{old}'.")
    return " ".join(text)


def decide(rows: list[dict], found: dict) -> list[Override]:
    out = []
    for row in rows:
        key = (row["gemeente_code"], row["street"])
        if key not in found:
            continue
        metres, f, shared = found[key]
        name = f["name"]
        sub = "local_landmark" if (row["category"], row.get("subcategory")) == ("place", "local_landmark") else "local_landscape_feature"
        kind, number = {"n": "node", "w": "way", "r": "relation"}[f["id"][0]], f["id"][1:]
        out.append(Override(*key, "place", sub, name, DESCRIPTION, CONFIDENCE,
                            source="osm_place", source_url=f"https://www.openstreetmap.org/{kind}/{number}",
                            notes=notes_for(row, name, metres, shared), rule=RULE))
    return out


def propose(ctx: Context) -> list[Override]:
    streets, features = _load()
    return decide(ctx.final, matches(streets, features))
