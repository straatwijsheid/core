"""Baseline for straatwijsheid#31: what is in tier 2 and how much of it can be verified without asking anyone.

  python src/tier2_screen.py            print the numbers
  python src/tier2_screen.py --list 15  also list the commonest labels and unverified examples

Reads the map as it stands now (reconcile.compute_final). No network. Four screens:

1. Tier 2 by source and category.
2. Label concentration: the same label answers many streets (Queen Juliana: 73), so verifying a label once verifies all its streets.
3. Cache coverage: how many labels already appear as the label or an alias of an item in build/enriched/wikidata_candidates.jsonl
   (the candidates fetched for the name matches), and how many of those name exactly one human, place or other item.
4. OpenStreetMap links: tier-2 things (species, objects) on a street that has an OSM etymology tag with a specific Wikidata item. Those are the
   things that can reach tier 1 (decision on #31: a species counts as tier 1 only with such a link).
"""
from __future__ import annotations

import argparse
import collections
import json
import re

import config
import enrich_wikidata as E
import reconcile
from osm_etymology import load as load_osm
from tiers import evidence_tier


def norm(s) -> str:
    return re.sub(r"\W", "", (s or "").lower())


def kind(h) -> str:
    p = set(h.get("p31") or [])
    return "person" if E.PERSON_QID in p else "place" if p & set(E.PLACE_TYPES) else "other"


def measure(list_n: int = 0, out=print) -> dict:
    rows = reconcile.compute_final()
    t2 = [r for r in rows if evidence_tier(r) == 2]
    res = {"streets": len(rows), "tier 2": len(t2)}
    out(f"{len(t2):,} of {len(rows):,} streets are tier 2")

    out("\n1. by source and category")
    for (s, c), n in collections.Counter((r["source"], r["category"]) for r in t2).most_common():
        out(f"   {s:22} {c:8} {n:6,}")

    out("\n2. label concentration (tier 2 with a label, by category)")
    for cat in ("person", "place", "thing"):
        labels = collections.Counter(r["entity_label"] for r in t2 if r["category"] == cat and r.get("entity_label") and r["source"] == "claude_knowledge")
        total = sum(labels.values())
        top = sum(n for _, n in labels.most_common(100))
        out(f"   {cat:7} {total:6,} streets, {len(labels):5,} distinct labels; the 100 commonest cover {top:,} ({top / max(total, 1):.0%})")
        if list_n:
            out("           " + ", ".join(f"{l} ({n})" for l, n in labels.most_common(list_n)))
        res[f"labels {cat}"] = len(labels)

    names = collections.defaultdict(dict)
    for line in (config.ENRICHED / "wikidata_candidates.jsonl").open(encoding="utf-8"):
        for h in json.loads(line)["hits"]:
            for n in (h.get("names") or []) + [h.get("label")]:
                names[norm(n)][h["qid"]] = h
    out("\n3. labels already in the cached candidates (label or alias of some item)")
    for cat, want in (("person", "person"), ("place", "place")):
        labels = collections.Counter(r["entity_label"] for r in t2 if r["category"] == cat and r.get("entity_label") and r["source"] == "claude_knowledge")
        found = {l: [h for h in names.get(norm(l), {}).values() if kind(h) == want] for l in labels}
        one = [l for l, hs in found.items() if len(hs) == 1]
        any_ = [l for l, hs in found.items() if hs]
        out(f"   {cat:7} {len(any_):5,} labels name a {want} item ({sum(labels[l] for l in any_):,} streets); exactly one: {len(one):,} ({sum(labels[l] for l in one):,} streets)")
        res[f"{cat} labels with one item"] = len(one)

    out("\n4. tier-2 things on a street with an OSM etymology link to a Wikidata item")
    tagged = {(r["gemeente_code"], r["street"]): [i for i in r["items"] if i.get("qid")] for r in load_osm()}
    things = [r for r in t2 if r["category"] == "thing"]
    linked = [r for r in things if tagged.get((r["gemeente_code"], r["street"]))]
    out(f"   {len(linked):,} of {len(things):,} tier-2 things ({len(linked) / max(len(things), 1):.1%}) could be verified from the OSM link")
    res["things with OSM link"] = len(linked)
    if list_n:
        for r in linked[:list_n]:
            out(f"   {r['gemeente']:14} {r['street']:28} {r.get('entity_label')} -> {[i['label'] for i in tagged[(r['gemeente_code'], r['street'])]][:2]}")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", type=int, default=0, metavar="N")
    measure(ap.parse_args().list)
