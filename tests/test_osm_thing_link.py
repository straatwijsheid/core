"""osm_thing_link: a tier-2 thing whose street OSM links to a Wikidata item keeps its answer and gains the evidence."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from rules import osm_thing_link as T      # noqa: E402
from rules.base import Context            # noqa: E402


def row(street, label, category="thing", sub="astronomy", source="claude_knowledge", tier_source=None):
    return {"gemeente_code": "GM1", "gemeente": "X", "street": street, "category": category, "subcategory": sub, "entity_label": label,
            "entity_description": "d", "confidence": 0.7, "source": source, "source_url": None, "notes": None, "evidence_tier": 2}


def rec(street, items):
    return {"gemeente_code": "GM1", "street": street, "via": "name:etymology:wikidata", "items": items}


def run(rows, recs):
    ctx = Context.__new__(Context)
    ctx.rows = {(r["gemeente_code"], r["street"]): r for r in rows}
    return T.propose(ctx, recs)


def test_the_answer_is_kept_and_the_osm_item_becomes_the_evidence():
    out = run([row("Orionstraat", "Orion")], [rec("Orionstraat", [{"qid": "Q8860", "label": "Orion", "category": None}])])
    assert len(out) == 1
    o = out[0]
    assert (o.category, o.subcategory, o.entity_label, o.source) == ("thing", "astronomy", "Orion", "osm_etymology") and o.source_url.endswith("/Q8860")


def test_other_rows_are_left_alone():
    items = [{"qid": "Q1", "label": "x", "category": None}]
    assert run([row("A", "Jan", category="person")], [rec("A", items)]) == []            # not a thing
    assert run([row("A", "Orion", source="osm_etymology")], [rec("A", items)]) == []     # not our own answer
    assert run([row("A", "Orion")], [rec("A", [{"label": "no item"}])]) == []            # no Wikidata item


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
    print("ok")
