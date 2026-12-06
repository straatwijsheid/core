"""Run with: python tests/test_verified.py (no network)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import enrich_wikidata as E
from rules import verified as V
from rules.base import Context

PAINTER, COMPOSER = "Q1028181", "Q36834"


def item(qid, label, names=(), occ=(), desc="", p31=None):
    return {"qid": qid, "label": label, "description": desc, "p31": p31 or [E.PERSON_QID], "occ": list(occ), "names": list(names), "sitelinks": 50}


def row(street, label, sub="artist_visual", source="claude_knowledge", category="person"):
    return {"gemeente": "A", "gemeente_code": "A", "street": street, "category": category, "subcategory": sub, "entity_label": label, "entity_description": "d",
            "confidence": 0.8, "source": source, "notes": None}


def ctx(rows):
    return Context([{"gemeente_code": "A", "name": r["street"], "buurt": "b", "wijk": None} for r in rows], rows, {}, set())


def test_one_human_with_the_label_or_an_alias_verifies_it():
    hits = [item("Q1", "Johannes Vermeer", ["Jan Vermeer"], [PAINTER], "Dutch painter"), item("Q2", "Vermeer", p31=["Q101352"])]
    assert V.verify(row("x", "Jan Vermeer"), hits)[0] == "verified"
    assert V.verify(row("x", "Nobody Known"), hits)[0] == "none"


def test_two_humans_or_a_clash_of_types_do_not_verify():
    two = [item("Q1", "Jan Vermeer", [], [PAINTER], "painter"), item("Q2", "Jan Vermeer", [], [COMPOSER], "composer")]
    assert V.verify(row("x", "Jan Vermeer"), two)[0] == "ambiguous"
    composer = [item("Q3", "Jan Vermeer", [], [COMPOSER], "Dutch composer")]
    assert V.verify(row("x", "Jan Vermeer", sub="artist_visual"), composer)[0] == "clash"
    assert V.verify(row("x", "Jan Vermeer", sub="other"), composer)[0] == "verified"


def test_a_namesake_of_no_known_type_does_not_verify_a_specific_answer():
    wrestler = [item("Q9", "Icarus", [], [], "American professional wrestler")]
    assert V.verify(row("x", "Icarus", sub="mythological_figure"), wrestler)[0] == "clash"


def test_a_far_more_prominent_namesake_verifies_but_two_comparable_ones_do_not():
    famous = [item("Q1", "Vincent van Gogh", [], [PAINTER], "Dutch painter"), item("Q2", "Vincent van Gogh", [], [PAINTER], "art dealer")]
    famous[0]["sitelinks"], famous[1]["sitelinks"] = 268, 4
    assert V.verify(row("x", "Vincent van Gogh", sub="artist_visual"), famous)[0] == "verified"
    assert V.verify(row("x", "Vincent van Gogh", sub="artist_visual"), famous)[1]["qid"] == "Q1"
    famous[1]["sitelinks"] = 100
    assert V.verify(row("x", "Vincent van Gogh", sub="artist_visual"), famous)[0] == "ambiguous"
    famous[0]["sitelinks"], famous[1]["sitelinks"] = 12, 0     # too little documentation to call it
    assert V.verify(row("x", "Vincent van Gogh", sub="artist_visual"), famous)[0] == "ambiguous"


def test_the_rule_keeps_the_answer_and_only_raises_its_evidence():
    cache = {"Jan Vermeer": [item("Q1", "Johannes Vermeer", ["Jan Vermeer"], [PAINTER], "Dutch painter")]}
    data = [row("Jan Vermeerstraat", "Jan Vermeer"), row("Hectorlaan", "Hector"), row("Vermeerweg", "Jan Vermeer", source="osm_etymology"), row("Parklaan", "Jan Vermeer", category="place")]
    out = V.propose(ctx(data), cache)
    assert [o.street for o in out] == ["Jan Vermeerstraat"]
    o = out[0]
    assert (o.category, o.subcategory, o.entity_label, o.source) == ("person", "artist_visual", "Jan Vermeer", "wikidata") and o.source_url.endswith("/Q1")


def place_item(qid, label, p31, desc=""):
    return {"qid": qid, "label": label, "names": [], "p31": p31, "occ": [], "description": desc, "sitelinks": 5}


def test_a_place_is_verified_when_one_place_of_our_kind_has_the_label():
    street, name, river, town = "Q79007", "Q101352", "Q4022", "Q532"
    hits = [place_item("Q1", "Demer", [river], "river in Belgium"), place_item("Q2", "Demer", [name]), place_item("Q3", "Demer", [street])]
    assert V.verify_place(row("x", "Demer", sub="river", category="place"), hits)[0] == "verified"
    assert V.verify_place(row("x", "Demer", sub="dutch_town", category="place"), hits)[0] == "clash"     # the only place is a river
    two = hits + [place_item("Q4", "Demer", [river])]
    assert V.verify_place(row("x", "Demer", sub="river", category="place"), two)[0] == "ambiguous"
    mixed = [place_item("Q5", "Gilze", [town]), place_item("Q6", "Gilze", [river])]
    assert V.verify_place(row("x", "Gilze", sub="dutch_town", category="place"), mixed)[0] == "verified"     # the other namesake is of another kind


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
    print("ok")
