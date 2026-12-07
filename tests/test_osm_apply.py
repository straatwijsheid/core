"""osm_apply helpers and the OSM rule's conflict handling (straatwijsheid#36). Run with: python tests/test_osm_apply.py (no network)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import osm_apply as A                 # noqa: E402
from rules import osm                 # noqa: E402
from rules.base import Context, Override   # noqa: E402


def entry(street, label, sub="musician_composer"):
    return {"gemeente_code": "A", "gemeente": "A", "street": street, "category": "person", "subcategory": sub, "entity_label": label}


def prop(street, label, sub="musician_composer"):
    return Override("A", street, "person", sub, label, "d", 0.85, source="osm_etymology", source_url="u", notes="n", rule="osm_etymology")


def test_new_differing_and_lost_entries_are_told_apart():
    stored = [entry("Bachstraat", "Bach"), entry("Rubensstraat", "Rubens", "artist_visual"), entry("Oudelaan", "Old")]
    proposed = [prop("Bachstraat", "Bach"), prop("Rubensstraat", "Rubens", "religious"), prop("Nieuwlaan", "New")]
    assert [o.street for o in A.new_entries(stored, proposed)] == ["Nieuwlaan"]
    assert A.differing(stored, proposed) == [("Rubensstraat", ("person", "artist_visual", "Rubens"), ("person", "religious", "Rubens"))]
    assert [o["street"] for o in A.lost(stored, [{"gemeente_code": "A", "street": "Bachstraat"}, {"gemeente_code": "A", "street": "Rubensstraat"}])] == ["Oudelaan"]


def row(street, category, sub, label, source, tier_source_note=None):
    return {"gemeente": "A", "gemeente_code": "A", "street": street, "category": category, "subcategory": sub, "entity_label": label,
            "entity_description": "d", "confidence": 0.8, "source": source, "notes": tier_source_note}


def rec(street, qid, label, category, sub):
    return {"gemeente": "A", "gemeente_code": "A", "street": street, "via": "name:etymology:wikidata", "items": [{"qid": qid, "label": label, "category": category, "subcategory": sub}]}


def propose(rows, recs, wd=None):
    ctx = Context([{"gemeente_code": "A", "name": r["street"], "buurt": "b", "wijk": None} for r in rows], rows, {}, set())
    osm._wikidata_qids = lambda: wd or {}
    return osm.propose(ctx, recs)


def test_osm_names_a_street_we_could_not_identify():
    out = propose([row("Bachstraat", "person", "unspecified_individual", None, "buurt_theme_override")], [rec("Bachstraat", "Q1339", "Johann Sebastian Bach", "person", "musician_composer")])
    assert [(o.street, o.entity_label, o.source) for o in out] == [("Bachstraat", "Johann Sebastian Bach", "osm_etymology")]


def test_a_conflict_of_kind_with_our_identified_answer_is_left_alone():
    out = propose([row("Beukenlaan", "thing", "flora", "Beech", "claude_knowledge")], [rec("Beukenlaan", "Q9", "Beuk (a person)", "person", "writer_poet")])
    assert out == []


def test_osm_wins_over_our_own_wikidata_match_when_it_names_a_different_item():
    ours = row("Jupiterweg", "thing", "flora", "Juniper", "wikidata")
    out = propose([ours], [rec("Jupiterweg", "Q319", "Jupiter", "thing", "flora")], wd={"Jupiterweg": "Q19264983"})
    assert [(o.street, o.entity_label) for o in out] == [("Jupiterweg", "Jupiter")]


def test_a_tier_one_answer_that_agrees_is_not_proposed_again():
    ours = row("Bachstraat", "person", "musician_composer", "Bach", "wikidata")
    assert propose([ours], [rec("Bachstraat", "Q1339", "Johann Sebastian Bach", "person", "musician_composer")], wd={"Bachstraat": "Q1339"}) == []


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
    print("ok")
