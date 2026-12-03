"""Baseline for straatwijsheid#74: how trustworthy are the people that Wikidata *name matches* give us?

  python src/wikidata_screen.py            print the numbers
  python src/wikidata_screen.py --list 20  also list examples from each group

It reads the answers as they stand without the manual corrections (reconcile.compute_final(upto="corrections")), so it measures the rules
and Wikidata alone. Four screens, each a number to compare before and after a change to the name matching:

1. Rejected matches: name matches (source `wikidata`) that a reviewed correction replaced with a different answer. Each is a known wrong match.
   After a fix the number still present should fall.
2. Tagged streets: streets that carry an OpenStreetMap etymology tag *and* have a name match. Right when both name the same Wikidata item.
3. The stage-name class: a person match whose label is one word, equal to the one-word street name (Erika, Hector, Kamille). The proposed
   tier cap would apply to these. It reports how many of them are known wrong, known right and unknown, and which famous names it would touch.
4. Finer type: the first role word of the description (painter, general, composer...) against the finer type given. A screen, not a count of errors.
"""
from __future__ import annotations

import argparse
import collections
import re
import sys

import overrides
import reconcile
from rules.base import core
from tiers import evidence_tier

ROLE = {   # first role word in a Wikidata description -> the finer types that fit it
    "painter": {"artist_visual"}, "sculptor": {"artist_visual"}, "artist": {"artist_visual"}, "architect": {"architect_or_historian", "architect"},
    "writer": {"writer_poet"}, "poet": {"writer_poet"}, "novelist": {"writer_poet"}, "playwright": {"writer_poet"}, "author": {"writer_poet"},
    "composer": {"musician_composer"}, "conductor": {"musician_composer"}, "pianist": {"musician_composer"}, "singer": {"musician_composer"}, "musician": {"musician_composer"},
    "politician": {"politician_statesman", "monarch_statesman"}, "statesman": {"politician_statesman", "monarch_statesman"}, "president": {"politician_statesman", "monarch_statesman"},
    "king": {"monarch_statesman"}, "queen": {"monarch_statesman"}, "prince": {"monarch_statesman"}, "emperor": {"monarch_statesman"},
    "general": {"military", "military_naval_or_politician"}, "admiral": {"military", "military_naval_or_politician"}, "soldier": {"military"}, "officer": {"military"},
    "physicist": {"scientist"}, "chemist": {"scientist"}, "astronomer": {"scientist"}, "mathematician": {"scientist"}, "scientist": {"scientist"}, "biologist": {"scientist"},
    "physician": {"scientist_physician", "scientist"}, "explorer": {"explorer"}, "navigator": {"explorer"}, "jurist": {"legal_scholar"}, "lawyer": {"legal_scholar"},
    "priest": {"religious"}, "bishop": {"religious"}, "saint": {"religious"}, "pope": {"religious"}, "missionary": {"religious"},
    "engineer": {"engineer", "inventor"}, "inventor": {"inventor", "engineer"}, "industrialist": {"industrialist"},
}
WORD = re.compile(r"[a-zà-ÿ]+")


def first_role(description: str):
    for w in WORD.findall((description or "").lower()):
        if w in ROLE:
            return w
    return None


def norm(s: str) -> str:
    return re.sub(r"\W", "", (s or "").lower())


def measure(list_n: int = 0, out=print) -> dict:
    base = {(r["gemeente_code"], r["street"]): r for r in reconcile.compute_final(upto="corrections")}
    wd = {k: r for k, r in base.items() if r.get("source") == "wikidata"}
    persons = {k: r for k, r in wd.items() if r["category"] == "person"}
    result = {"name matches (source wikidata)": len(wd), "of which persons": len(persons)}

    # 1. rejected by a reviewed correction
    rejected = {}
    for c in overrides.load_layer("corrections", disk=True):
        k = (c["gemeente_code"], c["street"])
        r = wd.get(k)
        if r is not None and (r["category"], r.get("subcategory"), r.get("entity_label")) != (c["category"], c.get("subcategory"), c.get("entity_label")):
            rejected[k] = (r, c)
    result["rejected by a correction"] = len(rejected)
    result["  of which persons"] = sum(1 for r, _ in rejected.values() if r["category"] == "person")

    # 2. tagged streets
    from osm_etymology import load
    tag = {}
    for rec in load():
        for it in rec["items"]:
            tag.setdefault((rec["gemeente_code"], rec["street"]), set()).add(it["qid"])
    qid_of = {}
    import json, config
    for line in (config.ENRICHED / "all_streets_wikidata.jsonl").open():
        o = json.loads(line)
        if o.get("wikidata_qid"):
            qid_of[o["street"]] = o["wikidata_qid"]
    right, wrong = set(), set()
    for k, qs in tag.items():
        if k in wd:
            (right if qid_of.get(k[1]) in qs else wrong).add(k)
    result["tagged streets with a name match: same item"] = len(right)
    result["tagged streets with a name match: different item"] = len(wrong)

    # 3. the stage-name class
    def stage(r):
        label, name = r.get("entity_label") or "", core(r["street"])
        return len(label.split()) == 1 and len(name.split()) == 1 and norm(label) == norm(name)
    flagged = {k for k, r in persons.items() if stage(r)}
    result["stage-name class (one word = one word, person)"] = len(flagged)
    result["  known wrong (rejected by a correction)"] = len(flagged & rejected.keys())
    result["  known right (OSM tag names the same item)"] = len(flagged & right)
    result["  unknown"] = len(flagged - rejected.keys() - right)
    result["famous names the cap would touch (tier 1 persons also tagged right)"] = len(flagged & right)

    # prominence: sitelinks of the matched item (from the candidate cache), for the stage-name class and for all person matches
    sitelinks = {}
    for line in (config.ENRICHED / "wikidata_candidates.jsonl").open():
        for h in json.loads(line)["hits"]:
            sitelinks[h["qid"]] = h.get("sitelinks", 0)
    bucket = lambda n: "0-9" if n < 10 else "10-29" if n < 30 else "30-99" if n < 100 else "100+"
    table = {}
    for name, keys in (("stage-name class", flagged), ("all person matches", set(persons))):
        t = collections.defaultdict(lambda: [0, 0])
        for k in keys:
            t[bucket(sitelinks.get(qid_of.get(k[1]), 0))][0 if k in rejected else 1] += 1
        table[name] = t
    result["_prominence"] = table

    # 4. finer type against the description's first role word
    off = {}
    for k, r in persons.items():
        w = first_role(r.get("entity_description"))
        if w and r.get("subcategory") not in ROLE[w]:
            off[k] = (w, r)
    result["finer type disagrees with the description's first role"] = len(off)

    for k, v in result.items():
        if k == "_prominence":
            continue
        out(f"{v:7}  {k}")
    out("\nwrong (rejected by a correction) / other, by sitelinks of the matched item (prominence):")
    for name, t in result["_prominence"].items():
        out(f"  {name:20}" + "  ".join(f"{b}: {t[b][0]}/{t[b][1]}" for b in ("0-9", "10-29", "30-99", "100+")))
    if list_n:
        def show(title, items):
            out(f"\n{title}")
            for k, r in list(items)[:list_n]:
                out(f"  {r['gemeente'][:12]:13}{r['street'][:28]:29}{r['category']}/{r.get('subcategory')}/{r.get('entity_label')}  [{(r.get('entity_description') or '')[:50]}]")
        show("rejected matches", ((k, r) for k, (r, c) in rejected.items()))
        show("stage-name class, unknown", ((k, persons[k]) for k in sorted(flagged - rejected.keys() - right)))
        show("stage-name class, known right", ((k, persons[k]) for k in sorted(flagged & right)))
        show("finer type vs first role", ((k, r) for k, (w, r) in off.items()))
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", type=int, default=0, metavar="N", help="also list N examples from each group")
    a = ap.parse_args(argv)
    measure(a.list)
    return 0


if __name__ == "__main__":
    sys.exit(main())
