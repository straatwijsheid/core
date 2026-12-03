"""A bare first name matched to a little-known person: not an identification (core#74).

The Wikidata name lookup takes a one-word street name (Erika, Hector, Kamille, Dido) and finds a person whose whole label is that word: a singer,
rapper or actor with a stage name. The match is exact, so it is stored as an externally verified namesake (tier 1), but nothing says the street is
named after that person. Of the 223 such matches in the data, 153 were already rejected by hand (see `python src/wikidata_screen.py`).

A person match is withdrawn when all of this holds:

* the street name is one word and the matched person's label is the same single word;
* the person is **not prominent**: on fewer than 30 Wikipedia/Wikimedia sites (`MIN_SITELINKS`), from the candidate lists
  (build/enriched/wikidata_candidates.jsonl);
* the person has **no Dutch Wikipedia article** (a person known to Dutch readers may well be a Dutch street's namesake: Lucebert, Belcampo, Lidwina).

What is left is the kind: a person, whom the name does not identify (tier 3). Famous single names (Erasmus, Hippocrates, Molière, Archimedes) stay.
On the data this was tested on, 72 matches were withdrawn: 62 already rejected by a correction, 10 not reviewed (Juliana, Valerius, Margriet).
Later layers, the street's own OpenStreetMap tag and corrections win, so a tagged or corrected street is unaffected."""
from __future__ import annotations

import json
import re

import config
from tiers import evidence_tier
from .base import Context, Override, core

RULE = "stage_name_match"
MIN_SITELINKS = 30
CANDIDATES = config.ENRICHED / "wikidata_candidates.jsonl"
DESCRIPTION = "A person's name; which person is not established"


def _norm(s) -> str:
    return re.sub(r"\W", "", (s or "").lower())


def is_stage_name(street: str, label: str) -> bool:
    """A one-word street name and a one-word person label that are the same word."""
    name = core(street)
    return len(name.split()) == 1 and len((label or "").split()) == 1 and _norm(name) == _norm(label)


def withdrawn(sitelinks, has_dutch_article) -> bool:
    return (sitelinks or 0) < MIN_SITELINKS and not has_dutch_article


def propose(ctx: Context, items: dict | None = None, qids: dict | None = None) -> list[Override]:
    """`items`: qid -> {"sitelinks", "nlwiki"} (the candidate lists) and `qids`: street -> the Wikidata item its name matched; both are read from build/enriched when not given."""
    if items is None:
        items = {}
        for line in CANDIDATES.open(encoding="utf-8"):
            for h in json.loads(line)["hits"]:
                items[h["qid"]] = h
    if qids is None:
        qids = {}
        for line in (config.ENRICHED / "all_streets_wikidata.jsonl").open(encoding="utf-8"):
            o = json.loads(line)
            if o.get("wikidata_qid"):
                qids[o["street"]] = o["wikidata_qid"]
    out = []
    for r in ctx.final:
        if r.get("source") != "wikidata" or r.get("category") != "person" or evidence_tier(r) != 1:
            continue
        label = r.get("entity_label")
        if not is_stage_name(r["street"], label):
            continue
        item = items.get(qids.get(r["street"]))
        if item is None or not withdrawn(item.get("sitelinks"), item.get("nlwiki")):
            continue
        out.append(Override(r["gemeente_code"], r["street"], "person", "unspecified_individual", None, DESCRIPTION, 0.4,
                            notes=f"Wikidata matched '{label}' ({(r.get('entity_description') or '').strip()[:60]}; {item.get('sitelinks') or 0} sitelinks, "
                                  f"no Dutch Wikipedia article) on the one-word name alone; the name is read as a person's name without identifying them", rule=RULE))
    return out
