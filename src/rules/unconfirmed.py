"""Automatic Wikidata matches that nothing independent supports (core#74).

The lookup takes the best-looking of the first few search results, so a street can show an obscure namesake as externally verified while
another plausible one exists. A verified Wikidata street is marked *unconfirmed* when all of this holds:

* the street's **own OpenStreetMap tag** does not name the same item;
* a **rival** exists: another item among the first 20 search results whose label or alias is the name (or nearly), not a disambiguation,
  family name, given name or street item, and for a person not something named after people (artwork, print, tram stop, school, crater);
* no **same-name support**: no other street of this name has an OpenStreetMap tag for the same item, or a reviewed answer naming the same one;
* no **neighbour support**: the streets around it do not fit the chosen item clearly better than every rival;
* the chosen item is not **dominant**: on 10 or more wikis, and on three times as many as any rival.

The name stays; only the evidence changes (source `wikidata_unconfirmed`, tier 2), and the review sheets ask about it. Being marked does not mean
being wrong: in a test on OpenStreetMap-tagged streets not seen while the rule was written, 55% of marked answers disagreed with the tag, against
15% of unmarked ones. So the rule never removes or replaces a name.

The candidate lists come from `src/wikidata_candidates.py` (build/enriched/wikidata_candidates.jsonl). The result is stored in the knowledge
repository as an ordinary layer, so a rebuild needs neither the lists nor the network. OpenStreetMap tags and corrections are later layers and win."""
from __future__ import annotations

import collections
import json
import math
import re
import unicodedata

import config
import enrich_wikidata as W
from names import adjacency
from names.candidates import TIER_WEIGHT, name_key
from rules.base import Override

RULE = "unconfirmed_match"
SOURCE = "wikidata_unconfirmed"
NOT_JUDGED = (RULE, "hamlet_names", "wikidata_verified")     # layers left out of the data this rule judges (a verified answer is not an automatic match)
CANDIDATES = config.ENRICHED / "wikidata_candidates.jsonl"

# disambiguation, family and given names, category, street, road: never somebody or somewhere a street is named after
NOT_A_NAMESAKE_TYPES = {"Q4167410", "Q101352", "Q202444", "Q12308941", "Q11879590", "Q3409032", "Q4167836", "Q79007", "Q34442"}
# artwork, print, tram stop, primary school, crater: named after a person, so no rival for that person (core#83)
NAMED_AFTER_PEOPLE_TYPES = {"Q179700", "Q11060274", "Q2175765", "Q9842", "Q55818"}
NOT_A_NAMESAKE = re.compile(r"\b(street|road|straat) in\b|disambiguation|doorverwijs|family name|given name|achternaam|voornaam|familienaam", re.I)
FAMILY = {"military": "power", "military_naval_or_politician": "power", "politician_statesman": "power", "royalty_nobility": "royal",
          "royal": "royal", "artist_visual": "art", "writer_poet": "letters", "musician_composer": "music", "scientist": "science",
          "engineer": "science", "mathematician": "science", "physician_medical": "science", "religious": "religion", "saint": "religion",
          "athlete": "sport"}
WEIGHTS = {"adjacent": 0.6, "buurt": 0.3, "wijk": 0.1}
MIN_FIT, FIT_MARGIN = 0.34, 0.15
DOMINANT_WIKIS, DOMINANT_FACTOR = 10, 3
EXACT_SIMILARITY = 0.9


def fold(text) -> str:
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", (text or "").lower()))


def born(description) -> int | None:
    d = description if isinstance(description, str) else ""
    m = (re.search(r"\(\D{0,6}(\d{3,4})\s*[-–—]", d) or re.search(r"born (?:in )?(\d{4})", d, re.I)
         or re.search(r"\b(1[0-9]{3})\s*[-–—]\s*1?\d{3,4}", d))
    return int(m.group(1)) if m else None


def rivals_of(core: str, hits: list[dict], chosen_qid) -> list[dict]:
    """The other items the name could just as well mean."""
    out = []
    person = any(c["qid"] == chosen_qid and W.PERSON_QID in c["p31"] for c in hits)
    skip = NOT_A_NAMESAKE_TYPES | (NAMED_AFTER_PEOPLE_TYPES if person else set())
    for c in hits:
        if c["qid"] == chosen_qid or set(c["p31"]) & skip or NOT_A_NAMESAKE.search(c["description"] or ""):
            continue
        exact = fold(core) in {fold(x) for x in c["names"] + [c["match"], c["label"]]}
        if exact or W.label_similarity(core, c.get("label_nl") or c["label"]) >= EXACT_SIMILARITY:     # lists fetched before core#168 have no label_nl
            out.append(c)
    return out


def kind_of_item(c: dict) -> str:
    if W.PERSON_QID in c["p31"]:
        return "person"
    return "place" if set(c["p31"]) & set(W.PLACE_TYPES) else "thing"


def fields_of(c: dict) -> set:
    found = {FAMILY[b] for b in W.bucket_occupations(c["occ"]) if b in FAMILY}
    d = c["description"] or ""
    if re.search(r"\bsaint\b|martyr|bishop", d, re.I):
        found.add("religion")
    if re.search(r"\bking\b|\bqueen\b|prince|princess|duke|duchess|\bcount\b", d, re.I):
        found.add("royal")
    if re.search(r"admiral|naval|general\b", d, re.I):
        found.add("power")
    return found


def fit(c: dict, rings: dict[str, list[dict]]) -> float:
    """0..1: how much the neighbours' namesakes look like this item (same category; for people the same field, born in the same age)."""
    total = score = 0.0
    category, fields, year = kind_of_item(c), fields_of(c), c["born"]
    for ring, members in rings.items():
        if not members:
            continue
        weight = [TIER_WEIGHT[m["evidence_tier"]] for m in members]
        same_category = sum(w for m, w in zip(members, weight) if m["category"] == category) / sum(weight)
        people = [(m, w) for m, w in zip(members, weight) if m["category"] == "person"]
        same_field = same_age = 0.0
        if category == "person" and people:
            same_field = sum(w for m, w in people if FAMILY.get(m["subcategory"]) in fields) / sum(w for _, w in people)
            dated = [(born(m["entity_description"]), w) for m, w in people if born(m["entity_description"])]
            if year is not None and dated:
                same_age = sum(w for y, w in dated if abs(y - year) <= 60) / sum(w for _, w in dated)
        total += WEIGHTS[ring]
        score += WEIGHTS[ring] * (same_category + same_field + same_age) / 3
    return score / total if total else 0.0


def dominant(chosen: dict | None, rivals: list[dict]) -> bool:
    return chosen is not None and chosen["sitelinks"] >= DOMINANT_WIKIS and all(chosen["sitelinks"] >= DOMINANT_FACTOR * c["sitelinks"] for c in rivals)


def neighbour_support(chosen: dict | None, rivals: list[dict], rings: dict) -> bool:
    if chosen is None:
        return False
    mine = fit(chosen, rings)
    return mine >= MIN_FIT and all(mine >= fit(c, rings) + FIT_MARGIN for c in rivals)


class Evidence:
    """What the rest of the data says: other streets of the same name, and the streets around one."""

    def __init__(self, rows: list[dict], wijk_of: dict, adjacent: dict, osm: list[dict]):
        self.rows = {(r["gemeente_code"], r["street"]): r for r in rows}
        self.adjacent, self.wijk_of = adjacent, wijk_of
        self.by_name, self.by_buurt, self.by_wijk = (collections.defaultdict(list) for _ in range(3))
        for r in rows:
            key = (r["gemeente_code"], r["street"])
            self.by_name[name_key(r["street"])].append(r)
            self.by_buurt[(r["gemeente_code"], r["buurt"])].append(key)
            self.by_wijk[(r["gemeente_code"], wijk_of.get(key))].append(key)
        self.osm = collections.defaultdict(set)
        self.tagged = {(r["gemeente_code"], r["street"]): {i.get("qid") for i in r["items"]} for r in osm}
        for r in osm:
            if len(r["items"]) == 1 and r["items"][0].get("qid") and r["items"][0].get("category"):
                self.osm[name_key(r["street"])].add((r["gemeente_code"], r["street"], r["items"][0]["qid"]))

    def same_name_support(self, key, label, description, qid) -> bool:
        """Evidence from outside the lookup that this name means this namesake."""
        from osm_report import label_agrees
        name = name_key(key[1])
        if any(q == qid and (g, s) != key for g, s, q in self.osm.get(name, ())):
            return True
        year = born(description)
        for r in self.by_name.get(name, ()):
            if (r["gemeente_code"], r["street"]) == key or r["source"] not in ("claude_knowledge", "web_search"):
                continue
            if r["entity_label"] and r["evidence_tier"] <= 2:
                other = born(r["entity_description"])
                if label_agrees(label, r["entity_label"]) and not (year and other and abs(year - other) > 5):
                    return True
        return False

    def rings(self, key) -> dict[str, list[dict]]:
        """The answers around a street: touching it, in its buurt, in its wijk. Never a street of the same name."""
        g, s = key
        name = name_key(s)
        keys = {"adjacent": [(g, n) for n in self.adjacent.get(key, [])], "buurt": self.by_buurt[(g, self.rows[key]["buurt"])],
                "wijk": self.by_wijk[(g, self.wijk_of.get(key))]}
        return {ring: [self.rows[k] for k in ks if k in self.rows and k != key and name_key(k[1]) != name
                       and self.rows[k]["category"] in ("person", "place", "thing") and self.rows[k]["evidence_tier"] <= 3]
                for ring, ks in keys.items()}


def assess(row: dict, hits: list[dict], cached_qid, evidence: Evidence) -> list[dict] | None:
    """For a verified Wikidata row: the rivals if the answer is unconfirmed, None if it stands."""
    core = W.core_name(row["street"])
    key = (row["gemeente_code"], row["street"])
    qid = next((c["qid"] for c in hits if c["label"] == row["entity_label"] and c["description"] == row["entity_description"]), None) or cached_qid
    chosen = next((c for c in hits if c["qid"] == qid), None)
    rivals = rivals_of(core, hits, qid)
    if not rivals or qid in evidence.tagged.get(key, ()) or dominant(chosen, rivals) or evidence.same_name_support(key, row["entity_label"], row["entity_description"], qid):
        return None
    return None if neighbour_support(chosen, rivals, evidence.rings(key)) else rivals


def describe(rivals: list[dict], shown: int = 3) -> str:
    items = sorted(rivals, key=lambda c: -c["sitelinks"])
    text = "; ".join(f"{c['label']} ({c['description'] or 'no description'}, {c['qid']})" for c in items[:shown])
    return f"Automatic Wikidata match, unconfirmed: nothing else supports it over {text}" + (f"; and {len(items) - shown} more" if len(items) > shown else "")


def verified(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["source"] == "wikidata" and r["evidence_tier"] == 1 and r["entity_label"]]


def load_candidates() -> dict[str, list[dict]]:
    if not CANDIDATES.exists():
        raise SystemExit(f"[{RULE}] no candidate lists at {config.rel(CANDIDATES)}: run  python src/wikidata_candidates.py  first")
    return {d["core"]: d["hits"] for d in (json.loads(line) for line in CANDIDATES.read_text().splitlines() if line.strip())}


def decide(rows: list[dict], candidates: dict, cached: dict, evidence: Evidence, previous: dict) -> tuple[list[Override], int]:
    """The layer's entries, and how many verified streets have no candidate list. Such a street keeps its earlier entry (if the answer is
    still the one that entry marked): a missing list must not silently confirm an answer."""
    out, missing = [], 0
    for r in verified(rows):
        key = (r["gemeente_code"], r["street"])
        hits = candidates.get(W.core_name(r["street"]))
        if hits is None:
            missing += 1
            old = previous.get(key)
            if old and old["entity_label"] == r["entity_label"]:
                out.append(Override(*key, old["category"], old.get("subcategory"), old["entity_label"], old.get("entity_description"),
                                    old["confidence"], source=SOURCE, source_url=old.get("source_url"), notes=old.get("notes"), rule=RULE))
            continue
        rivals = assess(r, hits, cached.get(r["street"]), evidence)
        if rivals is not None:
            out.append(Override(*key, r["category"], r.get("subcategory"), r["entity_label"], r["entity_description"], r["confidence"],
                                source=SOURCE, source_url=r.get("source_url"), notes=describe(rivals), rule=RULE))
    return out, missing


def propose(ctx) -> list[Override]:
    """The rule as the runner calls it. It judges the data as every *other* layer leaves it (corrections count as support, and a street that a
    correction or an OpenStreetMap tag already decides is not marked), so it computes that state itself rather than using `ctx.final`. The
    hamlet_names layer is left out too: it replaces matches this rule judges, and counting it would make the two undo each other."""
    import overrides
    import reconcile
    from osm_etymology import load as load_osm
    rows = reconcile.compute_final(exclude=NOT_JUDGED)
    cached = {}
    for line in (config.ENRICHED / "all_streets_wikidata.jsonl").read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            cached[r["street"]] = r.get("wikidata_qid")
    evidence = Evidence(rows, ctx.wijk_of, adjacency.load(), load_osm())
    previous = {(o["gemeente_code"], o["street"]): o for o in overrides.load_layer(RULE)}
    out, missing = decide(rows, load_candidates(), cached, evidence, previous)
    if missing:
        print(f"[{RULE}] {missing} verified streets have no candidate list (earlier marks are kept); run  python src/wikidata_candidates.py")
    return out
