"""Three-way agreement on a street's namesake (core#27): does the Wikidata search, the buurt and the nearest streets all point at it?

A flag beside the answer (`namesake_agreement` in streets_final.json); it never changes an answer or its confidence. The three voters,
each choosing among the cached candidates for the name (src/wikidata_candidates.py):

  search    the first search result that could be a namesake
  buurt     the candidate whose description best matches the descriptions of the other identified streets in the buurt
  nearest   the same, against the NEAREST nearest identified streets (a theme is often narrower than its buurt)

true: all three pick the very item the answer is (never just a name like it). false: all three could vote and at least one picks something else. null: not assessed (no
namesake, no candidate list, fewer than two candidates, the namesake is not among them, or a voter has nothing to go on).
It sorts answers, it does not prove them. Against gemeente answers with the gemeente's knowledge taken out (Amsterdam, Rotterdam, Den
Haag), true carried the gemeente's exact label on 88% of streets and false on 57% (some differences are only wording). The 96-98% measured
first applied only to names whose right item was known to be among the candidates. Agreement can still endorse a wrong item, most often when
the right one is not among the candidates. A majority of two was worse than the search alone, so nothing here overrules it. Neighbours are streets with an answer of tier 1-3, never one with the same name."""
from __future__ import annotations

import collections
import json
import math
import re

import config
import enrich_wikidata as W

FIELD = "namesake_agreement"
NEAREST = 6
CANDIDATES = config.ENRICHED / "wikidata_candidates.jsonl"
NOT_A_NAMESAKE = re.compile(r"family name|surname|given name|disambiguation|wikimedia|\b(street|road|square) in\b|^(street|road|lane|square)\b", re.I)
STOP = set("the and for from with who was were has had his her its their this that into also among other which most one two of in on at to "
           "a an is as by or de het een van en in op der den met voor die dat zijn was later born died member known well first part".split())
NAME_END = re.compile(r"(straatje|straat|laantje|laan|weg|hofje|hof|pad|paadje|kade|dreef|plein|gracht|singel|steeg|dijk|park|erf|gaarde|akker|"
                      r"veld|kamp|plantsoen|baan|burg|hage|horst|donk|stede|pas|gang|wal|ring)$")


def stem(street: str) -> str:
    """The name without its road word, so that Houtkade and Houtkadepad count as one name."""
    last = street.lower().split()[-1]
    return NAME_END.sub("", last).strip("-") or last


def tokens(text: str) -> frozenset:
    """The words of a description, plus the century of the first year in it."""
    words = {w for w in re.findall(r"[^\W\d_]{3,}", text.lower()) if w not in STOP}
    year = re.search(r"\b(1[0-9]\d\d|20[0-2]\d)\b", text)
    if year:
        words.add(f"c{int(year.group(1)) // 100 + 1}")
    return frozenset(words)


def plausible(hits: list[dict]) -> list[dict]:
    """The candidates that could be a namesake: described, and not a street or a name as such."""
    return [h for h in hits if h.get("description") and not NOT_A_NAMESAKE.search(h["description"])]


def answer_item(hits: list[dict], label: str, description: str | None = None, url: str | None = None) -> dict | None:
    """The one candidate the street's answer is: by its Wikidata page, else by label and description, else by a label (then an alias)
    only one candidate has. Names alone would not do: "Vondel" is a river's label and the poet's alias."""
    folded = label.casefold()
    for same in (lambda h: url and h.get("qid") and url.rstrip("/").endswith("/" + h["qid"]),
                 lambda h: str(h.get("label")).casefold() == folded and h.get("description") == description,
                 lambda h: str(h.get("label")).casefold() == folded,
                 lambda h: folded in (n.casefold() for n in h.get("names", ()))):
        found = [h for h in hits if same(h)]
        if found:
            return found[0] if len(found) == 1 else None
    return None


def pick(hits: list[dict], around: list[frozenset], idf: dict) -> dict | None:
    """The candidate whose description shares most with the descriptions around the street (rare words weigh most); None if none shares any."""
    if not around:
        return None
    profile = collections.Counter(t for words in around for t in words)

    def score(hit):
        words = tokens(hit["description"])
        return sum(idf.get(t, 0) * profile.get(t, 0) for t in words) / math.sqrt(len(words) or 1)

    best = max(hits, key=score)          # ties keep the search order
    return best if score(best) > 0 else None


def assess(row: dict, hits: list[dict], buurt: list[frozenset], nearest: list[frozenset], idf: dict) -> bool | None:
    hits = plausible(hits)
    label = row.get("entity_label")
    if not label or len(hits) < 2:
        return None
    answer = answer_item(hits, label, row.get("entity_description"), row.get("source_url"))
    if answer is None:
        return None
    votes = [hits[0], pick(hits, buurt, idf), pick(hits, nearest, idf)]
    if any(v is None for v in votes):
        return None
    return all(v is answer for v in votes)


def load_candidates() -> dict[str, list[dict]]:
    if not CANDIDATES.exists():
        return {}
    with CANDIDATES.open() as f:
        return {d["core"]: d["hits"] for d in map(json.loads, f)}


def annotate(final: list[dict]) -> collections.Counter:
    """Set FIELD on every row of streets_final, in place. Returns how many came out True, False and None."""
    candidates = load_candidates()
    for row in final:
        row[FIELD] = None
    wanted = [r for r in final if candidates and r.get("entity_label") and r["street"] and len(plausible(candidates.get(W.core_name(r["street"]), []))) > 1]
    if wanted:
        _vote(final, wanted, candidates)
    return collections.Counter(r[FIELD] for r in final)


def _vote(final: list[dict], wanted: list[dict], candidates: dict) -> None:
    import geopandas as gpd
    from shapely import STRtree

    import filecache
    from reconcile import load_streets

    streets = filecache.read(config.RAW / "streets.geojson", load_streets)[["gemeente_code", "name", "geometry"]]
    streets = streets.to_crs(28992).dissolve(by=["gemeente_code", "name"])
    shape = dict(zip(streets.index, streets.geometry.values))
    key = lambda r: (r["gemeente_code"], r["street"])
    seeds = [r for r in final if r.get("entity_description") and r["evidence_tier"] <= 3 and key(r) in shape]
    words = [tokens(r["entity_description"]) for r in seeds]
    names = [stem(r["street"]) for r in seeds]
    in_buurt = collections.defaultdict(list)
    for i, r in enumerate(seeds):
        in_buurt[(r["gemeente_code"], r.get("buurt"))].append(i)
    tree = STRtree([shape[key(r)] for r in seeds])

    documents = words + [tokens(h["description"]) for r in wanted for h in plausible(candidates[W.core_name(r["street"])])]
    seen = collections.Counter(t for d in documents for t in d)
    idf = {t: math.log(len(documents) / n) for t, n in seen.items()}

    for row in wanted:
        here = shape.get(key(row))
        if here is None:
            continue
        name = stem(row["street"])
        other = lambda i: names[i] != name
        for distance in (100, 300, 1000, 3000, 10000):
            near = [i for i in tree.query(here, predicate="dwithin", distance=distance) if other(i)]
            if len(near) >= NEAREST:
                break
        near.sort(key=lambda i: (here.distance(tree.geometries[i]), i))
        buurt = [words[i] for i in in_buurt.get((row["gemeente_code"], row.get("buurt")), []) if other(i)]
        row[FIELD] = assess(row, candidates[W.core_name(row["street"])], buurt, [words[i] for i in near[:NEAREST]], idf)
