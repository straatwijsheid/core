"""Streets named for the town hall (Raadhuisstraat, Raadhuisplein, Achter 't Raadhuis...).

The word itself says what the street is named after, so no individual building is asserted: tier 3. The stems are data
(`TOWN_HALL` in knowledge/global/vocabulary.json). A specific answer (tier 1 or 2) is left alone, except that the German
label "Rathaus", taken from the Dutch streets' Wikidata items, is replaced."""
from __future__ import annotations

import re

from tiers import KIND_ONLY_MARKER, evidence_tier

from .base import Override
from .vocabulary import vocab

RULE = "town_hall"
LABEL = "town hall"
WRONG_LABEL = "Rathaus"
ROADS = "straat|plein|laan|hof|park|plaza|dijk|weg"


def matches(name: str) -> bool:
    stems = "|".join(map(re.escape, vocab().get("TOWN_HALL", [])))
    return bool(stems) and bool(re.match(rf"^(?:(?:Oude|Nieuwe|Achter|Het|'t) +)*(?:{stems})(?:{ROADS})?$", name, re.I))


def propose(ctx) -> list[Override]:
    out = []
    for r in ctx.final:
        if not matches(r["street"]):
            continue
        tier = evidence_tier(r)
        if tier <= 2 and r.get("entity_label") != WRONG_LABEL:
            continue
        description = None if tier <= 2 else f"The raadhuis; from the name, {KIND_ONLY_MARKER}"
        out.append(Override(r["gemeente_code"], r["street"], "place", "local_landmark", LABEL, description, 0.7,
                            notes="Named for the town hall (raadhuis), by the word in the street name", rule=RULE))
    return out
