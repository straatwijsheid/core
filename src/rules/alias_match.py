"""A person matched to a namesake of the same name with a much smaller reputation: prefer the prominent one (core#74).

The Wikidata name lookup takes the best *label* match among the first five search results. For a street called Jan Vermeerstraat that is a
Dutch author born in 1962 labelled "Jan Vermeer" (0 Wikipedia sites), not Johannes Vermeer the painter (117 sites), whose aliases include "Jan Vermeer".
Both items are in the same search results.

This rule re-ranks inside the production winner's kind and only for persons: when another person among the same first five results has
the street's name as its label or an alias, and has at least `MIN_RATIO` times the winner's sitelinks (and more than `MIN_SITELINKS`), the street is
answered with that person. Places and family names are left as they are (a local river beats a famous namesake abroad: Vecht, Dintel, Amer).

The answer is tier 2, not tier 1: the alias says the person is *called* that, not that the street is named after them. Streets answered by
`stage_name_match` are reconsidered too (Beatrix, Juliana, Frederik are the Dutch royals, not a bare first name). Later layers, the street's own
OpenStreetMap tag and corrections win. Candidate lists: build/enriched/wikidata_candidates.jsonl (python src/wikidata_candidates.py)."""
from __future__ import annotations

import json
import re

import config
import enrich_wikidata as E
import osm_etymology
import overrides
from tiers import evidence_tier
from .base import Context, Override

RULE = "wikidata_alias_match"
MIN_RATIO = 2.0
MIN_SITELINKS = 10
WINDOW = 5                      # production looks at the first five search results
CANDIDATES = config.ENRICHED / "wikidata_candidates.jsonl"


def _norm(s) -> str:
    return re.sub(r"\W", "", (s or "").lower())


def is_person(hit) -> bool:
    return E.PERSON_QID in (hit.get("p31") or []) and "street in" not in (hit.get("description") or "").lower()


def finer_type(hit: dict) -> str:
    """The person's finer type, chosen the way the OpenStreetMap path chooses it: the most defining occupation by PRIORITY, then the description."""
    subs = {osm_etymology.OCCUPATION[o] for o in hit.get("occ") or [] if o in osm_etymology.OCCUPATION}
    for sub in osm_etymology.PRIORITY:
        if sub in subs:
            return sub
    desc = hit.get("description") or ""
    if re.search(r"\b(king|queen|prince|princess|emperor|duke|count|countess)\b", desc, re.I):
        return "monarch_statesman"
    if re.search(r"\bsaint\b|\bbishop\b|\bpriest\b|\bpope\b", desc, re.I):
        return "religious"
    return "other"


def better(core_name: str, winner: dict, hits: list[dict]) -> dict | None:
    """The more prominent person among `hits` whose label or alias is the street's name, or None."""
    nc = _norm(core_name)
    best = None
    for h in hits[:WINDOW]:
        if h["qid"] == winner["qid"] or not is_person(h):
            continue
        if nc not in {_norm(n) for n in (h.get("names") or []) + [h.get("label") or ""]}:
            continue
        if best is None or ((h.get("sitelinks") or 0), bool(h.get("nlwiki"))) > ((best.get("sitelinks") or 0), bool(best.get("nlwiki"))):
            best = h
    if best is None:
        return None
    s, w = best.get("sitelinks") or 0, winner.get("sitelinks") or 0
    return best if s >= MIN_SITELINKS and s >= MIN_RATIO * max(w, 1) else None


def propose(ctx: Context, cache: dict | None = None, rows: dict | None = None) -> list[Override]:
    """`cache`: core name -> candidate list, `rows`: street -> the lookup row (qid, core name); both read from build/enriched when not given."""
    if cache is None:
        cache = {}
        for line in CANDIDATES.open(encoding="utf-8"):
            o = json.loads(line)
            cache[o["core"]] = o["hits"]
    if rows is None:
        rows = {}
        for line in (config.ENRICHED / "all_streets_wikidata.jsonl").open(encoding="utf-8"):
            o = json.loads(line)
            if o.get("wikidata_qid") and o.get("source") == "wikidata" and o.get("category") == "person":
                rows[o["street"]] = o
    withdrawn = {(o["gemeente_code"], o["street"]) for o in overrides.load_layer("stage_name_match")}
    out = []
    for r in ctx.final:
        key = (r["gemeente_code"], r["street"])
        if not ((r.get("source") == "wikidata" and r.get("category") == "person" and evidence_tier(r) == 1) or key in withdrawn):
            continue
        lk = rows.get(r["street"])
        hits = cache.get(lk["core_name"]) if lk else None
        winner = next((h for h in hits or [] if h["qid"] == lk["wikidata_qid"]), None)
        if winner is None or not is_person(winner):
            continue
        new = better(lk["core_name"], winner, hits)
        if new is None:
            continue
        sub = finer_type(new)
        out.append(Override(r["gemeente_code"], r["street"], "person", sub, new["label"], (new.get("description") or "").strip() or None, 0.7,
                            source_url=f"https://www.wikidata.org/wiki/{new['qid']}",
                            notes=f"Wikidata matched '{winner['label']}' ({winner.get('sitelinks') or 0} sitelinks); '{new['label']}' ({new.get('sitelinks') or 0} sitelinks) "
                                  f"is also called '{lk['core_name']}' and is the better-known person; not confirmed that the street is named after them", rule=RULE))
    return out
