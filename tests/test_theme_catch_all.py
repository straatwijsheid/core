"""Run with: python tests/test_theme_catch_all.py (no network)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from reconcile import as_ordinary_word, assigns_a_kind, guesses_person, ordinary_words

DERIVED = "derived_from_street_classification"


def theme(category, subcategory=None, subthemes=None, source=DERIVED):
    return {"source": source, "category": category, "subcategory": subcategory, "subthemes": subthemes or []}


def test_a_derived_theme_of_catch_all_answers_assigns_nothing():
    assert not assigns_a_kind(theme("person", "unspecified_individual"))
    assert not assigns_a_kind(theme("thing", "other"))
    assert not assigns_a_kind(theme("mixed", subthemes=[{"subcategory": "other", "share": 0.5}, {"subcategory": "flora", "share": 0.3}]))


def test_a_theme_that_names_a_kind_still_does():
    assert assigns_a_kind(theme("person", "musician_composer"))
    assert assigns_a_kind(theme("mixed", subthemes=[{"subcategory": "flora", "share": 0.5}, {"subcategory": "other", "share": 0.3}]))


def test_hand_written_themes_are_trusted():
    assert assigns_a_kind(theme("person", "other", source="claude_reasoning"))


def test_the_kind_a_theme_would_assign():
    assert guesses_person(theme("person", "unspecified_individual"))
    assert not guesses_person(theme("mixed", subthemes=[{"category": "thing", "share": 0.5}, {"category": "person", "share": 0.4}]))


def test_an_ordinary_word_is_not_a_person_because_it_is_also_a_surname():
    words = ordinary_words()
    assert {"Bakkerstraat", "Oeverweg"} <= words and not {"Franklinstraat", "Evertsenstraat"} & words
    row = {"category": "person", "subcategory": "unspecified_individual", "entity_label": "Bakker", "source": "wikidata_surname_only"}
    as_ordinary_word(row)
    assert row["category"] == "unresolved" and row["entity_label"] is None and row["source"] == "surname_unsupported"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
