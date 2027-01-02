"""Run with: python tests/test_dutch_label.py (no network)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import enrich_wikidata as E
import wikidata_candidates as C
from rules import unconfirmed as U


def entity(p31, labels, descriptions=None):
    return {"claims": {"P31": [{"mainsnak": {"datavalue": {"value": {"id": q}}}} for q in p31]},
            "labels": {k: {"value": v} for k, v in labels.items()}, "descriptions": {k: {"value": v} for k, v in (descriptions or {}).items()}}


def lookup(street, results):
    """`results`: (qid, English label, English description, entity) in search order."""
    hits = [{"id": q, "label": label, "description": desc} for q, label, desc, _ in results]
    old = E.wd_search, E.wd_get_claims
    E.wd_search, E.wd_get_claims = lambda *a, **k: hits, lambda qids: {q: ent for q, _, _, ent in results}
    try:
        return E.lookup_street(street)
    finally:
        E.wd_search, E.wd_get_claims = old


def test_a_person_is_compared_by_the_dutch_label_and_stored_in_english_and_dutch():
    charlemagne = entity([E.PERSON_QID], {"nl": "Karel de Grote", "en": "Charlemagne"}, {"nl": "koning der Franken", "en": "King of the Franks"})
    r = lookup("Karel de Grotelaan", [("Q3044", "Charlemagne", "King of the Franks", charlemagne)])
    assert (r["source"], r["category"]) == ("wikidata", "person") and r["confidence"] == 0.9, r
    assert (r["wikidata_label"], r["wikidata_description"]) == ("Charlemagne", "King of the Franks")
    assert (r["wikidata_label_nl"], r["wikidata_description_nl"]) == ("Karel de Grote", "koning der Franken")


def test_a_place_with_another_english_name_is_no_longer_a_low_similarity_match():
    town = entity(["Q515"], {"nl": "Bastenaken", "en": "Bastogne"})
    r = lookup("Bastenakenstraat", [("Q1", "Bastogne", "city in Belgium", town)])
    assert (r["source"], r["category"], r["subcategory"]) == ("wikidata", "place", "city"), r


def test_the_label_for_all_languages_counts():
    assert E.name_similarity("Multatuli", {"label": "Eduard Douwes Dekker"}, entity([], {"mul": "Multatuli"})) == 1.0
    assert E.name_similarity("Wezel", {"label": "Wezel"}, entity([], {})) == 1.0


def test_a_loose_dutch_fit_does_not_count():
    kuwait = entity(["Q6256"], {"nl": "Koeweit", "en": "Kuwait"})
    assert lookup("Koedijk", [("Q817", "Kuwait", "country", kuwait)])["source"] == "wikidata_low_similarity"


def test_the_one_character_ij_is_read_as_two():
    assert E.label_similarity("IJzer", "\u0132zer") == 1.0


def test_candidate_lists_keep_the_dutch_label_and_description():
    got = C.slim("Q1", entity([], {"nl": "wezel", "en": "least weasel"}, {"nl": "zoogdier", "en": "mammal"}))
    assert (got["label_nl"], got["description_nl"]) == ("wezel", "zoogdier") and got["names"] == ["least weasel", "wezel"]


def test_a_rival_is_near_the_name_by_its_dutch_label():
    rival = {"qid": "Q2", "p31": [E.PERSON_QID], "description": "", "names": [], "match": None, "label": "Baldwin", "label_nl": "Boudewijns"}
    assert [c["qid"] for c in U.rivals_of("Boudewijn", [rival], "Q1")] == ["Q2"]


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
    print("ok")
