"""Verify a tier-2 answer against Wikidata: the person our answer names is a single item there (straatwijsheid#31).

A tier-2 answer says who a street is named after from general knowledge ("Queen Juliana", "Johannes Vermeer"). This rule looks the *label* up on
Wikidata (`python src/wikidata_labels.py person`, build/enriched/wikidata_label_candidates.jsonl) and verifies the answer when:

* exactly one **human** among the first ten search results has that label or an alias (no other person the label could mean), or one has at least
  `MIN_SITELINKS` Wikipedia sites and `MIN_RATIO` times as many as every other (a famous person and a relative or namesake: Vincent van Gogh, not his uncle), and
* the item's finer type (`person_kind`, the same function as the other paths) agrees with ours, unless ours is "other" or unspecified. A finer type of "other" on Wikidata's side does not agree: a lone modern namesake (a wrestler called Icarus, a darts player called Titan) must not verify a myth or a priest.

The answer does not change: same person, label and finer type. Only its evidence does (source Wikidata, tier 1), with the item linked. As for
every Wikidata match, this shows that the person exists and our reading is consistent with the item, not that a street is named after them.
Several humans with the label, or a clash of types, leave the answer at tier 2 for the review sheets. Later layers and corrections win."""
from __future__ import annotations

import json
import re

import config
import enrich_wikidata as E
import person_kind
from tiers import evidence_tier
from .base import Context, Override

RULE = "wikidata_verified"
LABELS = config.ENRICHED / "wikidata_label_candidates.jsonl"
VAGUE = ("other", "unspecified_individual", None)


def norm(s) -> str:
    return re.sub(r"\W", "", (s or "").lower())


def humans_called(label: str, hits: list[dict]) -> list[dict]:
    n = norm(label)
    return [h for h in hits if E.PERSON_QID in (h.get("p31") or []) and n in {norm(x) for x in (h.get("names") or []) + [h.get("label")]}]


def fits(sub, item: dict) -> bool:
    theirs = person_kind.person_subcategory(item.get("occ"), item.get("description"), item.get("qid"))
    return sub in VAGUE or theirs == sub or {sub, theirs} <= {"scientist", "scientist_physician", "physician_medical", "engineer"}


MIN_SITELINKS = 20      # a person this widely documented...
MIN_RATIO = 5.0         # ...and this much more than every other human of the label is the one a street means (Van Gogh, not his uncle)


def dominant(found: list[dict]) -> dict | None:
    """The one human of several with the label who is far more prominent than all the others, else None."""
    ranked = sorted(found, key=lambda h: -(h.get("sitelinks") or 0))
    top, second = (ranked[0].get("sitelinks") or 0), (ranked[1].get("sitelinks") or 0)
    return ranked[0] if top >= MIN_SITELINKS and top >= MIN_RATIO * max(second, 1) else None


def verify(row: dict, hits: list[dict]) -> tuple[str, dict | None]:
    """('verified', item) | ('ambiguous', None) | ('clash', item) | ('none', None)."""
    found = humans_called(row["entity_label"], hits)
    if not found:
        return "none", None
    if len(found) > 1:
        found = [dominant(found)] if dominant(found) else []
        if not found:
            return "ambiguous", None
    return ("verified" if fits(row.get("subcategory"), found[0]) else "clash"), found[0]


# Places (core#31 step 2). Search results for a place label are mostly not places: the street itself, a family name, a disambiguation page.
NOT_A_PLACE = {"Q2175765", "Q55488", "Q928830", "Q79007", "Q101352", "Q202444", "Q4167410", "Q5", "Q13406463", "Q4167836", "Q11266439"}    # street, family name, given name, disambiguation, human, list, category, template
STATION = {"Q2175765", "Q55488", "Q928830"}      # tram stop, railway station, metro station: named after the street, not the other way round
STRUCTURE = {"Q41176", "Q751876", "Q1497375", "Q12292478", "Q615810", "Q160742", "Q1497364"} | STATION   # building, castle, estate, manor, monastery...: not a town or a region
SETTLEMENT_SUBS = ("dutch_town", "foreign_town", "foreign_town_wwii", "dutch_east_indies", "south_africa", "dutch_region", "country")
WATER = {"Q63565252", "Q2043393", "Q131681", "Q2697967", "Q1233637", "Q37901", "Q1210950", "Q4022", "Q355304", "Q47521", "Q12284", "Q23397", "Q3215290", "Q187971", "Q1233637", "Q39816", "Q3253281"}   # river, watercourse, stream, canal, lake, lagoon, creek...
WATER_SUBS = ("river", "lake")
NOT_PLACE_WORDS = re.compile(r"\b(company|band|album|film|song|club|ship|novel|species|genus|surname|politician|footballer|singer|series|television|software|brand|album)\b", re.I)


def places_called(label: str, hits: list[dict]) -> list[dict]:
    n = norm(label)
    out = []
    for h in hits:
        p31 = set(h.get("p31") or [])
        if p31 & NOT_A_PLACE or NOT_PLACE_WORDS.search(h.get("description") or ""):
            continue
        if n in {norm(x) for x in (h.get("names") or []) + [h.get("label")]}:
            out.append(h)
    return out


def place_fits(sub, item: dict) -> bool:
    p31 = set(item.get("p31") or [])
    if sub in WATER_SUBS:
        return bool(p31 & WATER)
    return not p31 & WATER and not (sub in SETTLEMENT_SUBS and p31 & STRUCTURE)


def verify_place(row: dict, hits: list[dict]) -> tuple[str, dict | None]:
    found = places_called(row["entity_label"], hits)
    if not found:
        return "none", None
    fitting = [h for h in found if place_fits(row.get("subcategory"), h)]      # several places of that name, one of our kind
    if len(fitting) == 1:
        return "verified", fitting[0]
    return ("ambiguous", None) if fitting else ("clash", found[0])


def propose(ctx: Context, cache: dict | None = None) -> list[Override]:
    if cache is None:
        cache = {}
        if LABELS.exists():
            for line in LABELS.open(encoding="utf-8"):
                o = json.loads(line)
                cache[o["label"]] = o["hits"]
    out = []
    for r in ctx.final:
        if r.get("category") not in ("person", "place") or r.get("source") != "claude_knowledge" or not r.get("entity_label") or evidence_tier(r) != 2:
            continue
        status, item = (verify if r["category"] == "person" else verify_place)(r, cache.get(r["entity_label"], []))
        if status != "verified":
            continue
        who = "person" if r["category"] == "person" else "place"
        only = "the only" if len(humans_called(r["entity_label"], cache.get(r["entity_label"], []))) <= 1 or who == "place" else "by far the most prominent"
        out.append(Override(r["gemeente_code"], r["street"], r["category"], r.get("subcategory"), r["entity_label"], r.get("entity_description"), r.get("confidence") or 0.7,
                            source="wikidata", source_url=f"https://www.wikidata.org/wiki/{item['qid']}",
                            notes=f"Verified: '{item['label']}' ({(item.get('description') or '').strip()[:60]}; {item.get('sitelinks') or 0} sitelinks) is {only} {who} on Wikidata called "
                                  f"'{r['entity_label']}'; the answer is unchanged", rule=RULE))
    return out
