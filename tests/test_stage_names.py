"""Run with: python tests/test_stage_names.py (no network)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from rules import stage_names as S
from rules.base import Context


def row(street, label, source="wikidata", category="person", desc="Finnish singer"):
    return {"gemeente": "A", "gemeente_code": "A", "street": street, "category": category, "subcategory": "musician_composer", "entity_label": label,
            "entity_description": desc, "confidence": 0.9, "source": source, "notes": None}


def ctx(rows):
    return Context([{"gemeente_code": r["gemeente_code"], "name": r["street"], "buurt": "b", "wijk": None} for r in rows], rows, {}, set())


def test_a_stage_name_is_a_one_word_street_and_the_same_one_word_label():
    assert S.is_stage_name("Hectorlaan", "Hector") and S.is_stage_name("De Erikaweg", "Erika")
    assert not S.is_stage_name("Winston Churchilllaan", "Winston Churchill") and not S.is_stage_name("Churchillstraat", "Winston Churchill")
    assert not S.is_stage_name("Hectorlaan", "Hector of Troy")


def test_only_the_not_prominent_without_a_dutch_article_are_withdrawn():
    assert S.withdrawn(2, False) and S.withdrawn(None, False)
    assert not S.withdrawn(S.MIN_SITELINKS, False) and not S.withdrawn(5, True)


def test_the_rule_withdraws_only_what_all_the_conditions_say():
    rows = [row("Hectorlaan", "Hector"),                            # obscure singer -> withdrawn
            row("Erasmuslaan", "Erasmus", desc="humanist"),         # prominent -> stays
            row("Lucebertstraat", "Lucebert", desc="Dutch poet"),   # Dutch article -> stays
            row("Dantestraat", "Dante Alighieri"),                  # not a one-word label -> stays
            row("Hectorweg", "Hector", source="osm_etymology")]     # not a name match -> left alone
    items = {"Q1": {"sitelinks": 3, "nlwiki": False}, "Q2": {"sitelinks": 200, "nlwiki": True}, "Q3": {"sitelinks": 9, "nlwiki": True}, "Q4": {"sitelinks": 40, "nlwiki": True}}
    qids = {"Hectorlaan": "Q1", "Erasmuslaan": "Q2", "Lucebertstraat": "Q3", "Dantestraat": "Q4", "Hectorweg": "Q1"}
    out = {o.street: o for o in S.propose(ctx(rows), items, qids)}
    assert set(out) == {"Hectorlaan"}
    o = out["Hectorlaan"]
    assert (o.category, o.subcategory, o.entity_label) == ("person", "unspecified_individual", None)


if __name__ == "__main__":
    fails = 0
    for n, f in sorted(globals().items()):
        if n.startswith("test_"):
            try:
                f(); print("ok  ", n)
            except Exception:
                import traceback; fails += 1; print("FAIL", n); traceback.print_exc()
    sys.exit(1 if fails else 0)
