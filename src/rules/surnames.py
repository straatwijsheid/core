"""Streets matched only to a Wikidata 'family name' entry (person / unspecified_individual).

Wikidata has family-name entries for ordinary words (Molen, Park, Heuvel), so that match alone is
no evidence of a person. A person is named only when the surname is on the list of well-known ones
(global/famous_people.txt, with any road word) and the buurt backs that kind of person. Everything
else is left as it is: ordinary words are listed by name in global/not_surnames.txt."""
from __future__ import annotations

import collections

from .base import GLOBAL, Context, Override, core, read_lines

RULE = "bare_surname"
KIND = {"mus": "musician_composer", "wri": "writer_poet", "art": "artist_visual", "pol": "politician_statesman", "mon": "monarch_statesman",
        "nav": "military_naval_or_politician", "mil": "military", "sci": "scientist", "exp": "explorer", "avi": "aviation_pioneer",
        "arc": "architect_or_historian", "law": "legal_scholar", "rel": "religious"}
# politicians, soldiers and admirals share a naming theme (war leaders, statesmen): support is counted across the group
GROUP = {"politician_statesman": "leaders", "military": "leaders", "military_naval_or_politician": "leaders"}


def _grp(sub):
    return GROUP.get(sub, sub)


def famous() -> dict:
    out = {}
    for line in read_lines(GLOBAL / "famous_people.txt"):
        s, code, label = line.split("|")
        out[s] = (KIND[code], label)
    return out


def lookup(listed: dict):
    """street -> (kind, person) or None: the listed name itself, else the same surname with another road word (Tromplaan -> Trompstraat).
    A surname the list gives to two different people is only matched on the listed names."""
    by_core = collections.defaultdict(set)
    for street, entry in listed.items():
        by_core[core(street).lower()].add(entry)

    def find(street):
        entries = by_core.get(core(street).lower(), set())
        return listed.get(street) or (next(iter(entries)) if len(entries) == 1 else None)
    return find


def is_target(row) -> bool:
    return row["source"] == "wikidata_surname_only" and row.get("subcategory") == "unspecified_individual"


def _context(ctx: Context, row):
    nb = [y for y in ctx.neighbours(row) if y["source"] != "wikidata_surname_only"]
    return collections.Counter(y["subcategory"] for y in nb if y["category"] == "person" and y.get("subcategory") not in ("other", "unspecified_individual"))


def resolve(ctx: Context) -> list[Override]:
    find = lookup(famous())
    found = [(r, find(r["street"])) for r in ctx.final if is_target(r)]
    found = [(r, e) for r, e in found if e]
    # recognised surnames in one buurt back each other (Dongen's Hoge Akker: Aalto, Berlage, Gropius, Horta... all architects)
    mutual = collections.Counter((ctx.buurt(r), _grp(sub)) for r, (sub, _) in found)
    out = []
    for r, (sub, label) in found:
        buurt = ctx.buurt(r)
        support = sum(v for k, v in _context(ctx, r).items() if _grp(k) == _grp(sub)) + mutual[(buurt, _grp(sub))] - 1
        if support >= 2:
            out.append(Override(r["gemeente_code"], r["street"], "person", sub, label,
                                f"Identified from the name; the buurt '{buurt[1]}' has {support} other streets named after the same kind of person",
                                0.5, notes="Buurt-theme supported classification", rule=RULE))
    return out
