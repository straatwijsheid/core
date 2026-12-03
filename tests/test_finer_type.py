"""Run with: python tests/test_finer_type.py (no network)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import enrich_wikidata as E
import person_kind as P
from rules import finer_type as F
from rules.base import Context

COMPOSER, TEACHER, POET, PRIEST, PHYSICIAN = "Q36834", "Q205375", "Q49757", "Q250867", "Q39631"


def test_the_descriptions_first_role_breaks_a_tie_between_occupations():
    assert P.person_subcategory([COMPOSER, TEACHER], "Dutch composer, music critic and teacher") == "musician_composer"
    assert P.person_subcategory([POET, PRIEST], "Belgian poet, journalist, teacher, priest") == "writer_poet"
    assert P.person_subcategory([PRIEST, POET], "Dutch priest and poet") == "religious"


def test_without_a_role_in_the_text_the_priority_decides_and_without_occupations_the_text_alone():
    assert P.person_subcategory([POET, PRIEST], "") == "religious"
    assert P.person_subcategory([], "Italian Roman Catholic priest") == "religious"
    assert P.person_subcategory([], "Dutch king") == "monarch_statesman"
    assert P.person_subcategory([], "") == "other"


def hit(qid, desc, occ, p31=None):
    return {"qid": qid, "label": "x", "description": desc, "p31": p31 or [E.PERSON_QID], "occ": occ}


def row(street, sub, source="wikidata"):
    return {"gemeente": "A", "gemeente_code": "A", "street": street, "category": "person", "subcategory": sub, "entity_label": street, "entity_description": "d",
            "confidence": 0.9, "source": source, "notes": None}


def test_the_rule_changes_only_the_finer_type_and_keeps_tier_1():
    cache = {"Zweers": [hit("Q1", "Dutch composer", [COMPOSER, TEACHER])], "Hippo": [hit("Q2", "Greek physician", [PHYSICIAN])],
             "Ariadne": [hit("Q3", "princess in Greek mythology", [])], "Bosco": [hit("Q4", "Italian priest", [])]}
    rows = {n + "straat": {"street": n + "straat", "core_name": n, "wikidata_qid": q} for n, q in (("Zweers", "Q1"), ("Hippo", "Q2"), ("Ariadne", "Q3"), ("Bosco", "Q4"))}
    data = [row("Zweersstraat", "scientist"), row("Hipposstraat", "physician_medical"), row("Hippostraat", "physician_medical"),
            row("Ariadnestraat", "other"), row("Boscostraat", "other"), row("Boscolaan", "other", source="osm_etymology")]
    ctx = Context([{"gemeente_code": "A", "name": r["street"], "buurt": "b", "wijk": None} for r in data], data, {}, set())
    out = {o.street: o for o in F.propose(ctx, cache, rows)}
    assert set(out) == {"Zweersstraat", "Boscostraat"}      # same thing under another name, a myth and a non-name match are left alone
    o = out["Zweersstraat"]
    assert (o.category, o.subcategory, o.entity_label, o.source) == ("person", "musician_composer", "Zweersstraat", "wikidata")


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
    print("ok")
