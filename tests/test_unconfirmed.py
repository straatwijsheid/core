"""The unconfirmed-match rule: which automatic Wikidata answers stop counting as externally verified.
Run with: .venv/bin/python tests/test_unconfirmed.py"""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import tiers
from rules import unconfirmed as U


def item(qid, label, desc="", wikis=0, p31=("Q5",), born=None, occ=(), names=None):
    return {"qid": qid, "label": label, "description": desc, "sitelinks": wikis, "p31": list(p31), "occ": list(occ), "born": born,
            "names": names or [label], "match": label}


def street(name="Beatrixstraat", label="Beatrix", desc="countess", g="GM1", buurt="B", source="wikidata", tier=1, category="person", sub="other"):
    return {"gemeente_code": g, "street": name, "buurt": buurt, "category": category, "subcategory": sub, "entity_label": label,
            "entity_description": desc, "confidence": 0.9, "source": source, "evidence_tier": tier}


CHOSEN = item("Q1", "Beatrix", "countess", wikis=1)
RIVAL = item("Q2", "Beatrix", "another woman", wikis=2)


def assess(rows, hits, osm=()):
    return U.assess(rows[0], hits, None, U.Evidence(rows, {}, {}, list(osm)))


def tag(name, qid, g="GM1"):
    return {"gemeente_code": g, "street": name, "items": [{"qid": qid, "category": "person"}]}


def test_a_rival_and_no_support_marks_the_answer():
    assert [c["qid"] for c in assess([street()], [CHOSEN, RIVAL])] == ["Q2"]


def test_no_rival_stands():
    family = item("Q3", "Beatrix", "family name", p31=("Q101352",))
    elsewhere = item("Q4", "Something else", "a person")
    road = item("Q5000", "Beatrix", "street in Delft", p31=("Q618123",))
    assert assess([street()], [CHOSEN, family, elsewhere, road]) is None


def test_things_named_after_a_person_are_no_rivals():
    made_since = [item("Q8", "Beatrix", "public artwork", p31=("Q179700",)), item("Q9", "Beatrix", "tram stop", p31=("Q2175765",))]
    assert assess([street()], [CHOSEN, *made_since]) is None
    town = item("Q10", "Beatrix", "village", p31=("Q532",))
    assert assess([street()], [dict(town, qid="Q1", description="countess"), *made_since])          # only when the answer is a person


def test_an_alias_makes_a_rival():
    queen = item("Q6", "Beatrix of the Netherlands", "queen", wikis=2, names=["Beatrix of the Netherlands", "Beatrix"])
    queen["match"] = "Beatrix"
    assert assess([street()], [CHOSEN, queen])


def test_a_far_better_known_item_stands():
    assert assess([street()], [dict(CHOSEN, sitelinks=30), dict(RIVAL, sitelinks=10)]) is None
    assert assess([street()], [dict(CHOSEN, sitelinks=30), dict(RIVAL, sitelinks=11)])          # not three times as many
    assert assess([street()], [dict(CHOSEN, sitelinks=9), RIVAL])                               # too little known to dominate


def test_openstreetmap_supports_the_item():
    assert assess([street()], [CHOSEN, RIVAL], [tag("Beatrixstraat", "Q1")]) is None            # the street's own tag
    assert assess([street()], [CHOSEN, RIVAL], [tag("Beatrixlaan", "Q1", "GM2")]) is None       # another street of the name
    assert assess([street()], [CHOSEN, RIVAL], [tag("Beatrixlaan", "Q2", "GM2")])


def test_a_reviewed_answer_on_the_same_name_supports_the_item():
    other = street("Beatrixlaan", "Beatrix", "countess", g="GM2", source="claude_knowledge", tier=2)
    assert assess([street(), other], [CHOSEN, RIVAL]) is None
    assert assess([street(), dict(other, source="wikidata", evidence_tier=1)], [CHOSEN, RIVAL])  # the lookup cannot support itself


def test_neighbours_support_the_item_that_fits_them():
    rows = [street()] + [street(f"{n}straat", n, "painter (born 1600)", source="osm_etymology", sub="artist_visual") for n in ("Aa", "Bb", "Cc")]
    painter = dict(CHOSEN, occ=["painter"], born=1610)
    town = item("Q7", "Beatrix", "village", p31=("Q532",))
    assert assess(rows, [painter, town]) is None
    assert assess(rows, [dict(town, qid="Q1", description="countess"), painter | {"qid": "Q2"}])


def test_a_marked_answer_keeps_its_name_at_tier_2():
    rows = [street()]
    layer, missing = U.decide(rows, {"Beatrix": [CHOSEN, RIVAL]}, {}, U.Evidence(rows, {}, {}, []), {})
    (entry,) = layer
    assert missing == 0 and entry.entity_label == "Beatrix" and entry.source == U.SOURCE and "Q2" in entry.notes
    assert tiers.evidence_tier({f: getattr(entry, f) for f in ("category", "subcategory", "entity_label", "entity_description", "source", "notes")}) == 2


def test_a_missing_candidate_list_never_confirms_an_answer():
    rows = [street()]
    evidence = U.Evidence(rows, {}, {}, [])
    assert U.decide(rows, {}, {}, evidence, {}) == ([], 1)
    old = {("GM1", "Beatrixstraat"): {"category": "person", "entity_label": "Beatrix", "confidence": 0.9}}
    kept, missing = U.decide(rows, {}, {}, evidence, old)
    assert missing == 1 and [e.entity_label for e in kept] == ["Beatrix"]
    assert U.decide(rows, {}, {}, evidence, {k: dict(v, entity_label="Someone") for k, v in old.items()}) == ([], 1)


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print(f"ok    {name}")
            except Exception:
                failed += 1
                print(f"FAIL  {name}")
                traceback.print_exc()
    sys.exit(1 if failed else 0)
