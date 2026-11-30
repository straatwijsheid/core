"""Run with: .venv/bin/python tests/test_kpis.py   (no build needed)"""
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import kpis
from names.candidates import Candidate


def row(street, tier, category="person", label="Jan Ban", source="wikidata", way="street", code="GM0001"):
    return {"gemeente_code": code, "street": street, "evidence_tier": tier, "category": category, "subcategory": None,
            "entity_label": label, "source": source, "way_class": way}


def tag(street, category="person", label="Jan Ban", code="GM0001"):
    return {"gemeente_code": code, "street": street, "items": [{"category": category, "subcategory": None, "label": label}]}


def test_tier_shares_per_way_class():
    s = kpis.tier_shares([row("a", 1), row("b", 5, way="path"), row("c", 5)])
    assert s["all"] == {"n": 3, "1": 1, "2": 0, "3": 0, "4": 0, "5": 2}
    assert s["path"]["n"] == 1 and s["path"]["5"] == 1 and s["planned"]["n"] == 0


def test_osm_agreement_does_not_count_answers_taken_from_osm():
    rows = [row("agree", 2), row("disagree", 2, category="thing", label="Tree"), row("copied", 1, source="osm_etymology"),
            row("unknown", 5, category="unresolved", label=None)]
    got = kpis.osm_agreement({kpis.key(r): r for r in rows},
                             [tag("agree"), tag("disagree"), tag("copied"), tag("unknown"), tag("not ours")])
    assert got["tagged"] == 4 and got["tagged_not_in_our_streets"] == 1 and got["answer_taken_from_osm"] == 1
    assert got["independent_compared"] == 2 and got["independent_category_agree"] == 1 and got["independent_not_identified"] == 1


def test_compare_files_changes_by_kind():
    old = kpis.compute([row("up", 4, label=None), row("down", 1), row("swap", 2, label="A"), row("gone", 3)], [], with_resolver=False)
    new = kpis.compute([row("up", 2, source="corrections"), row("down", 5, category="thing", label=None), row("swap", 2, label="B"), row("fresh", 3)],
                       [], with_resolver=False)
    c = kpis.compare(old, new)
    assert c["added"] == ["GM0001|fresh"] and c["removed"] == ["GM0001|gone"]
    names = lambda kind: [k.split("|")[1] for k, _, _ in c[kind]]
    assert names("tier_better") == ["up"] and names("tier_worse") == ["down"] and names("category_changed") == ["down"]
    assert names("namesake_gained") == ["up"] and names("namesake_lost") == ["down"] and names("namesake_replaced") == ["swap"]
    text = kpis.report_changes(old, new, c, examples=5)
    assert "corrections 1" in text and "GM0001|swap" in text
    assert "named namesake" in kpis.report(new)


def test_a_finer_type_change_shows_on_its_own():
    def finer(street, subcategory, category="person"):
        return {**row(street, 1, category=category), "subcategory": subcategory}
    old = kpis.compute([finer("churchill", "military"), finer("same", "writer_poet"), finer("filled", None), finer("moved", "military")],
                       [], with_resolver=False)
    new = kpis.compute([finer("churchill", "politician_statesman"), finer("same", "writer_poet"), finer("filled", "scientist"),
                        finer("moved", "plant", category="thing")], [], with_resolver=False)
    c = kpis.compare(old, new)
    # a new category brings a new finer type with it, so "moved" is counted once, as a category change
    assert [k.split("|")[1] for k, _, _ in c["subcategory_changed"]] == ["churchill", "filled"]
    assert [k.split("|")[1] for k, _, _ in c["category_changed"]] == ["moved"] and not c["namesake_replaced"] and not c["tier_better"]
    text = kpis.report_changes(old, new, c, examples=5)
    assert "military -> politician_statesman 1" in text and "none -> scientist 1" in text
    assert "person.military/Jan Ban  ->  1 person.politician_statesman/Jan Ban" in text


def test_file_round_trip_is_reproducible():
    k = kpis.compute([row("a", 1)], [], with_resolver=False)
    with tempfile.TemporaryDirectory() as d:
        a, b = Path(d) / "a.json.gz", Path(d) / "b.json.gz"
        kpis.write(k, a); kpis.write(k, b)
        assert a.read_bytes() == b.read_bytes() and kpis.read(a) == k


def test_a_hidden_street_does_not_see_its_own_osm_tag():
    c = Candidate(("person", None), osm=[("GM0001", "Own", "Truth"), ("GM0002", "Other", "Elsewhere")])
    here = ("GM0001", "Own")
    assert c.mass(exclude=here) == c.mass() - 1.0 and set(c.labels(exclude=here)) == {"Elsewhere"}
    # asking for the street's own tag explicitly still includes it
    assert c.mass(exclude=here, own=here) > c.mass() and "Truth" in c.labels(exclude=here, own=here)


tests = [v for n, v in list(globals().items()) if n.startswith("test_")]
for t in tests:
    t()
print(f"{len(tests)}/{len(tests)} kpi tests pass")
