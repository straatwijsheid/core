"""Run with: python tests/test_alias_match.py (no network)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import enrich_wikidata as E
from rules import alias_match as A
from rules.base import Context


def hit(qid, label, sitelinks, names=(), occ=(), desc="Dutch painter", p31=None, nlwiki=True):
    return {"qid": qid, "label": label, "description": desc, "p31": p31 or [E.PERSON_QID], "occ": list(occ), "sitelinks": sitelinks, "nlwiki": nlwiki, "names": list(names)}


def ctx(rows):
    return Context([{"gemeente_code": r["gemeente_code"], "name": r["street"], "buurt": "b", "wijk": None} for r in rows], rows, {}, set())


def row(street, label="x", source="wikidata", category="person"):
    return {"gemeente": "A", "gemeente_code": "A", "street": street, "category": category, "subcategory": "other", "entity_label": label,
            "entity_description": "", "confidence": 0.9, "source": source, "notes": None}


def test_a_prominent_person_with_the_name_as_alias_beats_a_little_known_label_match():
    winner = hit("Q1", "Jan Vermeer", 0, desc="Vermeer, Jan, 1962-")
    painter = hit("Q2", "Johannes Vermeer", 117, names=["Johannes Vermeer", "Jan Vermeer"])
    assert A.better("Jan Vermeer", winner, [winner, painter])["qid"] == "Q2"


def test_the_alias_must_be_the_street_name_and_much_more_prominent():
    winner = hit("Q1", "Louise", 21, desc="British singer")
    princess = hit("Q2", "Princess Louise", 39, names=["Louise"])           # not twice as prominent
    stranger = hit("Q3", "Maria", 500, names=["Maria"])                    # not called Louise
    assert A.better("Louise", winner, [winner, princess, stranger]) is None
    assert A.better("Louise", winner, [winner, hit("Q4", "Louise of X", 60, names=["Louise"])])["qid"] == "Q4"
    assert A.better("Louise", hit("Q1", "Louise", 2), [hit("Q1", "Louise", 2), hit("Q5", "Louise Z", 6, names=["Louise"])]) is None   # below MIN_SITELINKS


def test_only_the_first_five_results_and_only_persons_count():
    winner = hit("Q1", "Jan", 1)
    late = [hit(f"L{i}", f"Other {i}", 1) for i in range(5)] + [hit("Q9", "Famous", 900, names=["Jan"])]
    assert A.better("Jan", winner, [winner] + late[:4] + late[4:]) is None
    place = hit("Q8", "Jan Mayen", 900, names=["Jan"], p31=["Q515"])
    assert A.better("Jan", winner, [winner, place]) is None


def test_the_rule_proposes_a_tier_2_person_with_the_wikidata_link_and_leaves_other_rows_alone():
    old = hit("Q1", "Jan Vermeer", 0)
    new = hit("Q2", "Johannes Vermeer", 117, names=["Jan Vermeer"], occ=["Q1028181"])
    cache = {"Jan Vermeer": [old, new], "Hector": [hit("Q3", "Hector", 3)]}
    rows = {"Jan Vermeerstraat": {"street": "Jan Vermeerstraat", "core_name": "Jan Vermeer", "wikidata_qid": "Q1"},
            "Hectorlaan": {"street": "Hectorlaan", "core_name": "Hector", "wikidata_qid": "Q3"}}
    data = [row("Jan Vermeerstraat"), row("Hectorlaan"), row("Jan Vermeerweg", source="osm_etymology")]
    data[2]["street"] = "Jan Vermeerweg"
    out = A.propose(ctx(data), cache, rows)
    assert [o.street for o in out] == ["Jan Vermeerstraat"]
    o = out[0]
    assert (o.category, o.entity_label, o.source) == ("person", "Johannes Vermeer", "claude_knowledge")
    assert o.source_url.endswith("/Q2") and o.rule == A.RULE


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
    print("ok")
