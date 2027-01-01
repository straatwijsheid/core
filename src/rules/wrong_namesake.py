"""Automatic Wikidata matches that name the wrong person for a street name (core#26).

The name lookup sometimes misses the person a Dutch street means (Queen Emma is not among the results for "Emma", so the Frankish queen
Hemma won) or takes a famous bearer of a first name (a singer for Irenestraat). Hand answers cover the earlier gemeenten; a new one
gets the match. Two things are done, both only to automatic answers:

1. The known cases are data (knowledge/global/wrong_namesakes.json): a street of that name whose answer carries one of the listed labels
   gets the reviewed answer (a person, place or thing), or becomes a person who is not identified.
2. A street named with one word, matched to a performer or athlete who goes by just that word (a singer for a first-name street), becomes
   a person who is not identified: nothing shows the street means them."""
from __future__ import annotations

import json
import re
import unicodedata

import config

from .base import Override, core, person

RULE = "wrong_namesake"
TABLE = config.GLOBAL / "wrong_namesakes.json"
AUTOMATIC = ("wikidata", "wikidata_unconfirmed")
PERFORMER = re.compile(r"\b(singer|actress|actor|rapper|dj|disc jockey|songwriter|musician|record producer|music producer|recording artist|footballer|"
                       r"(football|soccer|badminton|quake) player|wrestler|model|progamer|illusionist)\b", re.I)
NOT_A_PERFORMER = re.compile(r"\b(playwright|poet|composer|writer)\b", re.I)


def unaccented(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(ch))


def performer_on_one_name(row: dict) -> bool:
    """The match is a performer or athlete whose whole label is the street's one word."""
    label, description = row.get("entity_label") or "", row.get("entity_description") or ""
    return (bool(label) and " " not in label and unaccented(label) == unaccented(core(row["street"]))
            and bool(PERFORMER.search(description)) and not NOT_A_PERFORMER.search(description))


def table() -> dict:
    if not TABLE.exists():
        return {}
    return {k.lower(): v for k, v in json.loads(TABLE.read_text()).items() if not k.startswith("_")}


def propose(ctx, cases: dict | None = None) -> list[Override]:
    cases = table() if cases is None else cases
    out = []
    for r in ctx.final:
        if r.get("source") not in AUTOMATIC or r.get("category") != "person":
            continue
        case = cases.get(core(r["street"]).lower())
        if case and r.get("entity_label") not in case["wrong"]:
            case = None
        if case is None:
            if performer_on_one_name(r):
                out.append(person(r["gemeente_code"], r["street"], rule=RULE,
                                  notes=f"Automatic match '{r['entity_label']}' rejected: a performer or athlete who goes by the street's one word"))
            continue
        notes = f"Automatic match '{r['entity_label']}' rejected: {case['reason']}"
        if case.get("label"):
            out.append(Override(r["gemeente_code"], r["street"], case.get("category", "person"), case["subcategory"], case["label"],
                                case.get("description"), 0.75, notes=notes, rule=RULE))
        else:
            out.append(person(r["gemeente_code"], r["street"], notes=notes, rule=RULE))
    return out
