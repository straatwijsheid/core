"""One finer type per Wikidata person, whichever way the match was made (core#74, step 2).

The name-match path used to take the first occupation bucket in a dict, so Bernard Zweers, a composer, was a scientist, General Winkelman a
poet, and Don Bosco, a priest, "other". This rule re-reads the finer type of every name-matched person the way the OpenStreetMap path does
(`person_kind.person_subcategory`: the description's first role among the occupations, then a fixed priority), from the candidate lists
(build/enriched/wikidata_candidates.jsonl). `global/osm_entity_kinds.json` (Q-id -> category, subcategory, reason) is consulted first for either path,
so one reviewed item fixes every street that matched it.

Only the finer type changes: the person, the label, the evidence (Wikidata, tier 1) and the category stay. Not proposed: moving a type to "other",
or between names for the same thing (physician_medical = scientist_physician, engineer = scientist). Later layers, the street's own
OpenStreetMap tag and corrections win."""
from __future__ import annotations

import json
import re

import config
import enrich_wikidata as E
import osm_etymology
import person_kind
from tiers import evidence_tier
from .base import Context, Override

RULE = "wikidata_finer_type"
CANDIDATES = config.ENRICHED / "wikidata_candidates.jsonl"
SAME = {"physician_medical": "scientist_physician", "engineer": "scientist", "scientist_engineer": "scientist", "philips_engineer": "scientist"}


def canonical(sub):
    return SAME.get(sub, sub)


def kind_of(hit: dict) -> str | None:
    """The finer type of a person item: a reviewed entry first, then the shared function."""
    k = osm_etymology.KINDS.get(hit.get("qid"))
    if k:
        return k[1] if k[0] == "person" else None
    return person_kind.person_subcategory(hit.get("occ"), hit.get("description"), hit.get("qid"))


def propose(ctx: Context, cache: dict | None = None, rows: dict | None = None) -> list[Override]:
    if cache is None:
        cache = {}
        for line in CANDIDATES.open(encoding="utf-8"):
            o = json.loads(line)
            cache[o["core"]] = o["hits"]
    if rows is None:
        rows = {}
        for line in (config.ENRICHED / "all_streets_wikidata.jsonl").open(encoding="utf-8"):
            o = json.loads(line)
            if o.get("wikidata_qid"):
                rows[o["street"]] = o
    out = []
    for r in ctx.final:
        if r.get("source") != "wikidata" or r.get("category") != "person" or evidence_tier(r) != 1:
            continue
        lk = rows.get(r["street"])
        item = next((h for h in cache.get(lk["core_name"], []) if h["qid"] == lk["wikidata_qid"]), None) if lk else None
        if item is None or E.PERSON_QID not in (item.get("p31") or []):
            continue
        if re.search(r"mytholog|\b(god|goddess|deity|titan|legendary|fictional)\b", item.get("description") or "", re.I):
            continue                    # a figure of myth is not a historical person's occupation
        new = kind_of(item)
        old = r.get("subcategory")
        if new is None or new == "other" or canonical(new) == canonical(old):
            continue
        out.append(Override(r["gemeente_code"], r["street"], "person", new, r.get("entity_label"), r.get("entity_description"), r.get("confidence") or 0.75,
                            source="wikidata", source_url=r.get("source_url"),
                            notes=f"Finer type '{new}' (was '{old}') read from the person's occupations and description: {(item.get('description') or '').strip()[:70]}", rule=RULE))
    return out
