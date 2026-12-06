"""A tier-2 thing whose street OpenStreetMap links to a Wikidata item: the same answer, verified (straatwijsheid#31 step 3).

Our answer for a species, a star or an object comes from general knowledge ("Orion", "Opal", "Wool"). When the mappers tagged the street's
name:etymology:wikidata (or its own Wikidata item says what it is named after) with a specific item, that is external evidence for the same
answer. The answer does not change (same category, kind, label and description); only its evidence does (source osm_etymology, tier 1, the item
linked). It is the mapper's statement that the street is named after the item, so it needs no match on the label, but a street where the tagged
item is of a different category than ours (a church building for "Church", classified as a conflict by `osm_report`) is left alone, and so is any
street in the rule's exclusions (reviewed: the tagged item is not what our answer says, e.g. cow's milk for the Milky Way).
`osm_etymology` itself cannot do this: the tagged items of these streets have no usable kind of their own (OSM item types the table does not know)."""
from __future__ import annotations

from tiers import evidence_tier
from .base import Context, Override

RULE = "osm_thing_link"


def propose(ctx: Context, records: list) -> list[Override]:
    from osm_report import classify_pair
    out = []
    for rec in records:
        row = ctx.rows.get((rec["gemeente_code"], rec["street"]))
        items = [i for i in rec["items"] if i.get("qid")]
        if row is None or not items or row.get("category") != "thing" or row.get("source") != "claude_knowledge" or evidence_tier(row) != 2 or not row.get("entity_label"):
            continue
        if classify_pair(row, rec)[0] != "unusable":
            continue
        first = items[0]
        out.append(Override(rec["gemeente_code"], rec["street"], "thing", row.get("subcategory"), row["entity_label"], row.get("entity_description"),
                            row.get("confidence") or 0.7, source="osm_etymology", source_url=f"https://www.wikidata.org/wiki/{first['qid']}",
                            notes=f"OpenStreetMap {rec['via']}: {', '.join(i['qid'] for i in items)} ('{first.get('label') or first['qid']}'); the answer is unchanged", rule=RULE))
    return out
