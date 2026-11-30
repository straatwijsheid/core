"""The map's data: loads the classified streets and buurten, turns them into GeoJSON features and writes the files the page loads
(one script per gemeente, the buurt polygons and the search index, each also pre-gzipped)."""
import gzip
import json

import geopandas as gpd
import numpy as np
import shapely

import config
import gemeenten
import review_sheet
from map_style import CATEGORY_COLORS, TRUSTED_ENTITY_SOURCES, subgroup_color
from tiers import evidence_tier

W = {"path": "p", "planned": "c"}   # way_class -> the one-letter code in the feature properties (streets carry none)


def round_geom(g, nd=5):
    """~1 m precision plus ~0.5 m simplification: invisible on the map, ~3x smaller."""
    g = g.simplify(0.000005, preserve_topology=True)
    return shapely.transform(g, lambda c: np.round(c, nd))


def load():
    """(streets, buurten, themes, gemeente codes in name order, codes of the analysed gemeenten)."""
    streets = gpd.read_file(config.RAW / "streets.geojson")
    # a street name can exist in several gemeenten, and so can a gemeente name: everything is keyed by (gemeente_code, name)
    final = {(r["gemeente_code"], r["street"]): r
             for r in json.loads((config.ENRICHED / "streets_final.json").read_text())}
    import themes as themes_mod
    themes = {(t["gemeente_code"], t["buurt"]): t
              for t in themes_mod.with_codes(json.loads((config.ENRICHED / "buurt_themes_full.json").read_text()))["buurten"]}
    buurten = gpd.read_file(config.RAW / "buurten.geojson")
    streets["geometry"] = streets.geometry.apply(round_geom)
    buurten["geometry"] = buurten.geometry.apply(round_geom)

    keys = list(zip(streets["gemeente_code"], streets["name"]))
    for field, default in (("category", "unresolved"), ("subcategory", None), ("confidence", None),
                           ("source", None), ("entity_label", None), ("entity_description", None),
                           ("buurt_theme", None), ("source_url", None), ("evidence_tier", None), ("notes", None)):
        streets[field] = [final.get(k, {}).get(field, default) for k in keys]

    streets["analyzed"] = [k in final for k in keys]
    streets["evidence_tier"] = [int(t) if t == t and t is not None else evidence_tier(final[k]) if k in final else 5
                                for t, k in zip(streets["evidence_tier"], keys)]
    gemeente_codes = sorted(streets["gemeente_code"].unique(), key=lambda c: (gemeenten.name_of(c), c))   # in name order, as before
    analyzed_gemeenten = set(streets.loc[streets["analyzed"], "gemeente_code"])
    return streets, buurten, themes, gemeente_codes, analyzed_gemeenten


def build_features(streets, buurten, themes, gemeente_codes, analyzed_gemeenten):
    """(buurt features, street features) per gemeente, the colour palette the street features index into, and the review sheets found."""
    bfeats = {g: [] for g in gemeente_codes}
    for _, row in buurten.iterrows():
        theme = themes.get((row["gemeente_code"], row["name"]))
        props = {"n": row["name"], "w": row["wijk"], "g": row["gemeente_code"].lower()}   # g: the map's gemeente id, so a click can load it
        if theme:
            props.update(t=theme["theme"], c=CATEGORY_COLORS.get(theme["category"], "#9ca3af"), f=theme["confidence"])
        else:
            # not labeled: outline only, so the area is still visible; o=1 if analyzed but no streets
            props["o"] = int(row["gemeente_code"] in analyzed_gemeenten)
        bfeats[row["gemeente_code"]].append({"type": "Feature", "properties": props, "geometry": row["geometry"].__geo_interface__})

    palette = []
    def color_index(c):
        if c not in palette:
            palette.append(c)
        return palette.index(c)

    feats = {g: [] for g in gemeente_codes}
    # which streets a gemeente's published review sheet asks about, and under which heading: read from the sheet, so a popup link never
    # points at a street that is not there
    sheets = {}
    for g in gemeente_codes:
        sp = review_sheet.sheet_path(g)
        if sp.exists():
            sheets[g] = review_sheet.placements(sp.read_text())
    for _, row in streets.iterrows():
        # color only reflects a specific, identified namesake (real entity_label);
        # everything else is thin gray with one shared "origin not identified" tooltip
        # (a buurt's naming theme is shown by the buurt polygon itself)
        geom = row["geometry"].__geo_interface__
        entity = row["entity_label"] if isinstance(row["entity_label"], str) and row["entity_label"] else None
        if entity and row["source"] not in TRUSTED_ENTITY_SOURCES:
            entity = None  # e.g. a weak Wikidata guess: don't present it as identified
        if entity is None or not row.get("analyzed", True):
            gprops = {"n": row["name"]}
            if W.get(row.get("way_class")):
                gprops["w"] = W[row["way_class"]]
            if row.get("analyzed", True):
                gprops["t"] = int(row["evidence_tier"])
                gsub = row["subcategory"] if isinstance(row["subcategory"], str) and row["subcategory"] else ""
                gprops["c"] = row["category"] if isinstance(row["category"], str) else "unresolved"
                gprops["s"] = gsub
            if row.get("analyzed", True) and row["name"] in sheets.get(row["gemeente_code"], {}):
                gprops["a"] = sheets[row["gemeente_code"]][row["name"]]       # anchor of its buurt/section in the gemeente's review sheet
            feats[row["gemeente_code"]].append({"type": "Feature", "properties": gprops, "geometry": geom})
            continue
        subcat = row["subcategory"] if isinstance(row["subcategory"], str) and row["subcategory"] else None
        _, color = subgroup_color(row["category"], subcat)
        conf = row["confidence"]
        conf = None if conf is None or conf != conf else conf
        props = {"n": row["name"], "k": color_index(color), **({"w": W[row["way_class"]]} if W.get(row.get("way_class")) else {}), "e": entity, "c": row["category"], "s": subcat or "",
                 "f": conf, "l": "high" if (conf or 0) >= 0.75 else "medium" if (conf or 0) >= 0.5 else "low",
                 "b": row["source"] if isinstance(row["source"], str) else "", "t": int(row["evidence_tier"])}
        for key, field in (("d", "entity_description"), ("u", "source_url")):
            if isinstance(row[field], str) and row[field]:
                props[key] = row[field]
        if row["name"] in sheets.get(row["gemeente_code"], {}):
            props["a"] = sheets[row["gemeente_code"]][row["name"]]           # a named street the sheet asks about (e.g. an unconfirmed match)
        feats[row["gemeente_code"]].append({"type": "Feature", "properties": props, "geometry": geom})
    return bfeats, feats, palette, sheets


def write_data(streets, buurten, gemeente_codes, bfeats, feats, sheets) -> list[dict]:
    """Writes data/*.js(.gz) and returns the registry: one entry per gemeente for the page's panel."""
    # one script per gemeente, loaded on demand (a <script> rather than fetch() so the map
    # still works when streets_map.html is opened straight from disk)
    data_dir = config.OUTPUT / "data"
    data_dir.mkdir(exist_ok=True)
    for old in list(data_dir.glob("*.js")) + list(data_dir.glob("*.js.gz")):
        old.unlink()

    def write_js(path, text):
        path.write_text(text)
        path.with_name(path.name + ".gz").write_bytes(gzip.compress(text.encode("utf-8"), 9, mtime=0))

    registry = []
    for g in gemeente_codes:
        gid = g.lower()                                  # the map's id for a gemeente, and its data file name: data/gm0772.js
        payload = {"type": "FeatureCollection", "features": feats[g]}
        write_js(data_dir / f"{gid}.js",
            f"(window.GM_DATA=window.GM_DATA||{{}})[{json.dumps(gid)}]="
            + json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + ";\n")
        gs = streets[streets["gemeente_code"] == g]
        minx, miny, maxx, maxy = gs.total_bounds
        registry.append({"id": gid, "name": gemeenten.name_of(g), "streets": len(gs), "bounds": [[miny, minx], [maxy, maxx]],
                         **({"rv": str(review_sheet.sheet_path(g).relative_to(config.KNOWLEDGE))} if g in sheets else {})})
    allb = [f for g in gemeente_codes for f in bfeats[g]]
    write_js(data_dir / "buurten.js",
        "window.GM_BUURTEN=" + json.dumps({"type": "FeatureCollection", "features": allb},
                                          separators=(",", ":"), ensure_ascii=False) + ";\n")
    # search index: [name, gemeente id, south, west, north, east(, way class)]; coordinates to ~10 m
    def bbox(geom):
        minx, miny, maxx, maxy = geom.bounds
        return [round(miny, 4), round(minx, 4), round(maxy, 4), round(maxx, 4)]
    search = {"s": [[r["name"], r["gemeente_code"].lower(), *bbox(r["geometry"]), W.get(r.get("way_class"), "")] for _, r in streets.iterrows()],
              "b": [[r["name"], r["gemeente_code"].lower(), *bbox(r["geometry"])] for _, r in buurten.iterrows()]}
    write_js(data_dir / "search.js", "window.GM_SEARCH=" + json.dumps(search, separators=(",", ":"), ensure_ascii=False) + ";\n")
    return registry
