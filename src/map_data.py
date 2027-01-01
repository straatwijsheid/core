"""The map's data: loads the classified streets and buurten, turns them into GeoJSON features and a search index for the page (map_gl.py),
and writes the small name lists the website's contribution form reads (data/lookup/, see `write_lookup`) and the counts behind its
statistics pages (data/stats/, see `write_stats`)."""
import json
import re
import shutil
import unicodedata

import geopandas as gpd
import numpy as np
import shapely

import config
import gemeenten
import knowledge
import localized
import overrides
import review_sheet
from rules import species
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
                           ("buurt_theme", None), ("source_url", None), *((f"{f}_{l}", None) for f in ("entity_description", "notes") for l in localized.OPTIONAL),
                           ("evidence_tier", None), ("notes", None), ("derived_by_rule", None)):
        streets[field] = [final.get(k, {}).get(field, default) for k in keys]

    streets["analyzed"] = [k in final for k in keys]
    streets["evidence_tier"] = [int(t) if t == t and t is not None else evidence_tier(final[k]) if k in final else 5
                                for t, k in zip(streets["evidence_tier"], keys)]
    gemeente_codes = sorted(streets["gemeente_code"].unique(), key=lambda c: (gemeenten.name_of(c), c))   # in name order, as before
    analyzed_gemeenten = set(streets.loc[streets["analyzed"], "gemeente_code"])
    return streets, buurten, themes, gemeente_codes, analyzed_gemeenten


def basis(row) -> str:
    """The key of the popup's "Basis" text (map_style.SOURCE_LABELS): the source, except that a rule's answer says it is a rule's."""
    source = row["source"] if isinstance(row["source"], str) else ""
    rule = row.get("derived_by_rule")
    return "rule" if source == "claude_knowledge" and isinstance(rule, str) and rule else source


def reason(row, field: str = "notes") -> str | None:
    """A reviewer's reason for this street (corrections.json), which the popup shows. Other notes are the pipeline's bookkeeping and stay out."""
    note = row.get(field)
    if isinstance(note, str) and note.startswith(overrides.CORRECTION_NOTE):
        return note[len(overrides.CORRECTION_NOTE):].strip() or None
    return None


def translated(row) -> dict:
    """The popup's Dutch and Frisian texts (`d_nl`, `r_fy`, ...), only where there are any: the map falls back to `d` and `r`."""
    out = {}
    for lang in localized.OPTIONAL:
        d, r = row.get(f"entity_description_{lang}"), reason(row, f"notes_{lang}")
        out.update({k: v for k, v in ((f"d_{lang}", d), (f"r_{lang}", r)) if isinstance(v, str) and v})
    return out


def namesake_names() -> dict:
    """The namesakes' names in Dutch and Frisian, where they differ from the English `entity_label`: {category: {English: {"nl": ...}}}, from the
    knowledge repository's global/namesake_names.json. The English name stays the namesake's identity; these are only for showing it."""
    return knowledge.read_json(knowledge.global_dir() / "namesake_names.json", {})


def translated_name(names: dict, category: str, entity: str) -> dict:
    """`e_nl`, `e_fy` for a street's namesake, only where there are any: the map falls back to `e`."""
    return {f"e_{l}": v for l, v in names.get(category, {}).get(entity, {}).items() if l in localized.OPTIONAL}


def build_features(streets, buurten, themes, gemeente_codes, analyzed_gemeenten):
    """(buurt features, street features) per gemeente, the colour palette the street features index into, and the review sheets found."""
    bfeats = {g: [] for g in gemeente_codes}
    for _, row in buurten.iterrows():
        theme = themes.get((row["gemeente_code"], row["name"]))
        props = {"n": row["name"], "w": row["wijk"], "g": row["gemeente_code"].lower()}   # g: the map's gemeente id, so a click can load it
        if theme:
            props.update(t=theme["theme"], c=CATEGORY_COLORS.get(theme["category"], "#9ca3af"), f=theme["confidence"],
                         **{f"t_{l}": v for l, v in localized.translations(theme["theme"]).items()})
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
    names = namesake_names()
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
                if reason(row):
                    gprops["r"] = reason(row)
                    gprops.update({k: v for k, v in translated(row).items() if k.startswith("r_")})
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
                 "b": basis(row), "t": int(row["evidence_tier"])}
        props.update(translated_name(names, row["category"], entity))
        english = row["entity_description"] if isinstance(row["entity_description"], str) else None
        dutch = species.dutch_description(english, props.get("e_nl", entity))
        if dutch:
            props["d_nl"] = dutch
        for key, field in (("d", "entity_description"), ("u", "source_url")):
            if isinstance(row[field], str) and row[field]:
                props[key] = row[field]
        if reason(row):
            props["r"] = reason(row)
        props.update(translated(row))
        if row["name"] in sheets.get(row["gemeente_code"], {}):
            props["a"] = sheets[row["gemeente_code"]][row["name"]]           # a named street the sheet asks about (e.g. an unconfirmed match)
        feats[row["gemeente_code"]].append({"type": "Feature", "properties": props, "geometry": geom})
    return bfeats, feats, palette, sheets


LOOKUP_SCHEMA = 1                      # the shape of data/lookup/v1/: v1 only ever gains fields; a breaking change goes in v2/ beside it
GEMEENTE_ID = re.compile(r"^gm\d{4}$")


def _order(name: str) -> tuple:
    """Sort key without regard to case or accents (the map's search folds them the same way), then the exact name so the order is fixed."""
    folded = "".join(c for c in unicodedata.normalize("NFD", name.casefold()) if not unicodedata.combining(c))
    return (folded, name)


def lookup_files(entries: list[dict], names_by_gemeente: dict[str, list]) -> dict[str, dict]:
    """The name lists the website's contribution form reads, as {path under data/lookup/v1/: payload}.

    `entries`: one {"id": "gm0772", "name", "province", ["historic": True]} per gemeente. `names_by_gemeente`: street names by that id.
    `gemeenten.json` lists the gemeenten (by name, then id); `streets/<id>.json` has that gemeente's street names, each once, sorted, so the form
    loads only the gemeente a visitor picks. Names only: no geometry, no answers. Several ways can share a name (a street and a path), hence once.
    """
    files = {}
    for e in entries:
        if not GEMEENTE_ID.match(e["id"]) or not e["name"] or not e["province"]:
            raise ValueError(f"gemeente entry {e!r} needs an id like gm0772, a name and a province")
    for e in sorted(entries, key=lambda e: (*_order(e["name"]), e["id"])):
        names = {n.strip() for n in names_by_gemeente.get(e["id"], []) if isinstance(n, str) and n.strip()}
        files[f"streets/{e['id']}.json"] = {"schema": LOOKUP_SCHEMA, "id": e["id"], "streets": sorted(names, key=_order)}
    files["gemeenten.json"] = {"schema": LOOKUP_SCHEMA, "gemeenten": [
        {"id": e["id"], "name": e["name"], "province": e["province"], **({"historic": True} if e.get("historic") else {})}
        for e in sorted(entries, key=lambda e: (*_order(e["name"]), e["id"]))]}
    return files


def write_lookup(data_dir, entries, names_by_gemeente) -> None:
    """Writes data/lookup/v1/. Plain .json only: GitHub Pages compresses it on the way out, and the form is never opened from disk.
    The folder is rewritten completely so a gemeente that was removed leaves no list behind."""
    root = data_dir / "lookup" / "v1"
    shutil.rmtree(data_dir / "lookup", ignore_errors=True)
    for rel, payload in lookup_files(entries, names_by_gemeente).items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")


STATS_SCHEMA = 1                       # the shape of data/stats/v1/: the same rule as the lookup lists, v1 only ever gains fields
WAY_CLASSES = ("street", "path", "planned")


FRYSLAN = "Fryslân"   # the one province where Frisian texts are expected


def text_counts(streets, themed, entries: list[dict]) -> tuple[dict, dict]:
    """How much of the long-form text exists in each language: ({gemeente id: counts}, distinct street descriptions).

    `streets`: one (gemeente id, tier, {language: description}) per street; only identified streets (tiers 1 and 2) count. `themed`: one
    (gemeente id, {language: theme}) per buurt with a theme. A language is counted only where the text itself exists, never for the
    fallback the map shows. The distinct descriptions are what a translator has left to do: many streets share one."""
    counts = {e["id"]: {k: dict.fromkeys(localized.LANGUAGES, 0) for k in ("street_descriptions", "buurt_themes")} for e in entries}
    fryslan = {e["id"] for e in entries if e["province"] == FRYSLAN}
    # a translated text is one whose English is distinct and has that translation on some street
    distinct = {"all": {l: set() for l in ("en", "nl")}, "fryslan": {l: set() for l in ("en", "fy")}}
    for gid, tier, texts in streets:
        if tier not in (1, 2) or not texts.get(localized.DEFAULT):
            continue
        for lang in localized.LANGUAGES:
            if texts.get(lang):
                counts[gid]["street_descriptions"][lang] += 1
                for scope, seen in distinct.items():
                    if lang in seen and (scope == "all" or gid in fryslan):
                        seen[lang].add(texts[localized.DEFAULT])
    for gid, texts in themed:
        for lang in localized.LANGUAGES:
            if texts.get(localized.DEFAULT) and texts.get(lang):
                counts[gid]["buurt_themes"][lang] += 1
    return counts, {scope: {l: len(v) for l, v in seen.items()} for scope, seen in distinct.items()}


def stats_file(rows, entries: list[dict], provenance: dict, descriptions=(), themed=()) -> dict:
    """The counts the website's statistics pages read, as the payload of data/stats/v1/gemeenten.json.

    `rows`: one (gemeente id, way class, evidence tier) per street. `entries`: as for `lookup_files`. Per gemeente and way class, the number of
    streets at each tier, 1 to 5. Counts, not shares: the website adds them up per province and for the country, and counts from different
    dates can be added up when gemeenten merge. `descriptions` and `themed`: see `text_counts`.
    """
    counts = {e["id"]: {w: [0] * 5 for w in WAY_CLASSES} for e in entries}
    for gid, way, tier in rows:
        way = way if isinstance(way, str) and way else "street"       # as in reconcile.py
        if way not in WAY_CLASSES or tier not in (1, 2, 3, 4, 5):
            raise ValueError(f"cannot count a street of {gid}: way class {way!r}, tier {tier!r}")
        counts[gid][way][tier - 1] += 1
    texts, distinct = text_counts(descriptions, themed, entries)
    return {"schema": STATS_SCHEMA, **{k: provenance[k] for k in ("generated_at", "code", "knowledge")},
            "distinct_descriptions": distinct,
            "gemeenten": [{"id": e["id"], "name": e["name"], "province": e["province"], "tiers": counts[e["id"]], "texts": texts[e["id"]]}
                          for e in sorted(entries, key=lambda e: (*_order(e["name"]), e["id"]))]}


def write_stats(data_dir, streets, buurten, themes, provenance: dict) -> None:
    """Writes data/stats/v1/gemeenten.json from the map's streets (as `load` returns them), so the counts are those of the map beside it.
    `provenance` dates the file: it says which build the counts describe."""
    ids = streets["gemeente_code"].str.lower()
    entries = [{"id": g.lower(), "name": gemeenten.label_of(g), "province": gemeenten.province_of(g)} for g in streets["gemeente_code"].unique()]
    way = streets["way_class"] if "way_class" in streets else [None] * len(streets)
    tiers = [int(t) for t in streets["evidence_tier"]]
    columns = {l: streets["entity_description" + ("" if l == localized.DEFAULT else f"_{l}")] for l in localized.LANGUAGES}
    descriptions = ((gid, tier, {l: v for l, v in zip(columns, values) if isinstance(v, str)})
                    for gid, tier, *values in zip(ids, tiers, *columns.values()))
    shown = ((code, themes.get((code, name))) for code, name in zip(buurten["gemeente_code"], buurten["name"]))
    on_map = {e["id"] for e in entries}   # a buurt of a gemeente without streets has nowhere to be counted
    themed = ((code.lower(), {localized.DEFAULT: t["theme"], **localized.translations(t["theme"])}) for code, t in shown
              if t and code.lower() in on_map)
    payload = stats_file(zip(ids, way, tiers), entries, provenance, descriptions, themed)
    path = data_dir / "stats" / "v1" / "gemeenten.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")


# gemeenten whose own published data some namesakes come from (source `gemeente_data`): the credit each one's terms ask for. The map
# shows it while that gemeente's streets or buurt colours are on screen (knowledge's ATTRIBUTION.md says what is taken from whom).
GEMEENTE_CREDITS = {"GM0080": "Gemeente Leeuwarden", "GM0363": "Gemeente Amsterdam (CC0)", "GM0599": "Gemeente Rotterdam (CC-BY 4.0)"}


def credits_for(sources_by_gemeente: dict[str, set]) -> dict[str, str]:
    """{gemeente code: credit} for those that use their gemeente's data. Raises for one with no credit on record: it must not go out uncredited."""
    using = [g for g, sources in sources_by_gemeente.items() if "gemeente_data" in sources]
    missing = sorted(set(using) - set(GEMEENTE_CREDITS))
    if missing:
        raise SystemExit(f"No credit for the gemeente data of {', '.join(missing)}: add it to map_data.GEMEENTE_CREDITS and NOTICE.md")
    return {g: GEMEENTE_CREDITS[g] for g in using}


def write_data(streets, buurten, gemeente_codes, sheets) -> tuple[list[dict], dict]:
    """Writes data/lookup/, and returns the registry (one entry per gemeente for the page's panel) and the search index."""
    data_dir = config.OUTPUT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    registry, lookup_entries = [], []
    credit = credits_for({g: set(sources.dropna()) for g, sources in streets.groupby("gemeente_code")["source"]})
    for g in gemeente_codes:
        gid = g.lower()                                  # the map's id for a gemeente
        gs = streets[streets["gemeente_code"] == g]
        lookup_entries.append({"id": gid, "name": gemeenten.label_of(g), "province": gemeenten.province_of(g),
                               **({"historic": True} if gemeenten.index()[g].get("historic") else {})})
        minx, miny, maxx, maxy = gs.total_bounds
        registry.append({"id": gid, "name": gemeenten.label_of(g), "streets": len(gs), "bounds": [[miny, minx], [maxy, maxx]],
                         **({"rv": str(review_sheet.sheet_path(g).relative_to(config.KNOWLEDGE))} if g in sheets else {}),
                         **({"cr": credit[g]} if g in credit else {})})
    # search index: [name, gemeente id, south, west, north, east(, way class)]; coordinates to ~10 m
    def bbox(geom):
        minx, miny, maxx, maxy = geom.bounds
        return [round(miny, 4), round(minx, 4), round(maxy, 4), round(maxx, 4)]
    search = {"s": [[r["name"], r["gemeente_code"].lower(), *bbox(r["geometry"]), W.get(r.get("way_class"), "")] for _, r in streets.iterrows()],
              "b": [[r["name"], r["gemeente_code"].lower(), *bbox(r["geometry"])] for _, r in buurten.iterrows()]}
    write_lookup(data_dir, lookup_entries, {g.lower(): list(names) for g, names in streets.groupby("gemeente_code")["name"]})
    return registry, search
