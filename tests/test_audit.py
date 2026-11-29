"""Run with: .venv/bin/python tests/test_audit.py   (no build needed)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import audit


def row(i, tier, source="claude_knowledge", notes="manually researched (claude_knowledge)", category="person", label="Jan Ban", code="GM0001"):
    return {"gemeente_code": code, "gemeente": "Ergens" if code != audit.EINDHOVEN else "Eindhoven", "street": f"Straat {i}", "buurt": "B",
            "evidence_tier": tier, "source": source, "notes": notes, "category": category, "subcategory": "writer_poet",
            "entity_label": label, "entity_description": "a | writer"}


def population():
    rows, i = [], 0
    for tier, source, notes, label in [(1, "wikidata", "", "A"), (2, "claude_knowledge", audit.GENERAL, "B"), (2, "osm_place", "x", "C"),
                                       (3, "title_heuristic", "x", None), (4, "buurt_theme_fallback", "x", None), (4, "wikidata_thing_match", "x", None)]:
        for n in range(120):
            i += 1
            rows.append(row(i, tier, source, notes, label=label, code=audit.EINDHOVEN if n % 3 == 0 else "GM0001"))
    for r in rows[::7]:                                                  # as in the real data: a missing text field is NaN
        r["buurt"] = r["entity_description"] = float("nan")
    rows += [row(9000, 5), row(9001, 3, category="unresolved")]          # claim nothing: never sampled
    return rows


def test_strata_cover_only_claims():
    got = {audit.stratum(r) for r in population()}
    assert got == {name for name, _, _ in audit.STRATA} | {None}


def test_draw_is_fixed_sized_and_disjoint():
    a, b = audit.draw_sample(population()), audit.draw_sample(list(reversed(population())))
    assert a == b                                                        # same seed, same sample, whatever the input order
    assert len(a["main"]) == sum(n for _, _, n in audit.STRATA) == 200 and len(a["eindhoven"]) == audit.EXTRA_EINDHOVEN
    assert not {i["key"] for i in a["main"]} & {i["key"] for i in a["eindhoven"]}
    assert all(i["gemeente_code"] == audit.EINDHOVEN for i in a["eindhoven"])
    assert a["population"] == {name: 120 for name, _, _ in audit.STRATA}
    assert "nan" not in audit.sheet("T", "i", a["eindhoven"], lambda it: it.get("buurt") or "no buurt")


def test_sheet_is_blind_and_round_trips():
    s = audit.draw_sample(population())
    text = audit.sheet("T", "intro", s["main"], lambda it: it["gemeente"])
    for hidden in ("claude_knowledge", "buurt_theme_fallback", "osm_place", "tier"):
        assert hidden not in text, hidden
    parsed = audit.parse_sheet(text)
    assert len(parsed) == 200 and all(v == (None, "") for v in parsed.values())   # the how-to table is not read as rows
    filled = text.replace("|  |  |", "| y |  |", 1).replace("|  |  |", "| N | thing: an apple |", 1)
    got = [v for v in audit.parse_sheet(filled).values() if v[0]]
    assert got == [("right", ""), ("wrong", "thing: an apple")]
    try:
        audit.parse_sheet(text.replace("|  |  |", "| maybe |  |", 1))
    except ValueError as e:
        assert "unknown verdict" in str(e)
    else:
        raise AssertionError("a bad verdict must be refused")


def test_weighting_uses_true_shares():
    per = {"a": {"judged": 10, "right": 10}, "b": {"judged": 10, "right": 0}}
    estimate, low, high = audit.weighted(per, {"a": 900, "b": 100}, "right")
    assert abs(estimate - 0.9) < 1e-9 and low < 0.9 < high               # not 0.5, and not certain even at 10 of 10
    assert audit.weighted({"a": per["a"], "b": {"judged": 0, "right": 0}}, {"a": 9, "b": 1}, "right") is None
    low, high = audit.wilson(0, 0)
    assert (low, high) == (0.0, 1.0)


def test_changes_since_the_sample():
    items = [{"id": f"{i:03d}", "key": f"GM0001|S{i}", "stratum": "general", "gemeente": "E", "street": f"S{i}",
              "claim": {"category": "person", "subcategory": None, "label": "Old"}} for i in range(1, 7)]
    verdicts = {"001": ("right", ""), "002": ("wrong", "thing: apple"), "003": ("wrong", "place, a farm"), "004": ("partly", "person: other"),
                "005": ("right", ""), "006": ("unsure", "")}

    def now(category, label):
        return {"category": category, "subcategory": None, "entity_label": label}
    current = {"GM0001|S1": now("person", "New"), "GM0001|S2": now("thing", "Apple"), "GM0001|S3": now("thing", None),
               "GM0001|S4": now("person", "Other"), "GM0001|S5": now("person", "Old"), "GM0001|S6": now("thing", None)}
    c = {k: [i["id"] for i, _ in v] for k, v in audit.changes(items, verdicts, current).items()}
    assert c == {"broke": ["001"], "kind_fixed": ["002"], "kind_still_wrong": ["003"], "rejudge": ["004"]}


def test_report_reads_before_any_verdicts_and_after():
    s = audit.draw_sample(population())
    current = {audit.key(r): r for r in population()}
    empty = audit.score_report(s, {i["id"]: (None, "") for i in s["main"] + s["eindhoven"]}, current)
    assert "not yet" in empty and "200 not looked at yet" in empty
    all_right = audit.score_report(s, {i["id"]: ("right", "") for i in s["main"] + s["eindhoven"]}, current)
    assert "right: 100%" in all_right and "Eindhoven extra set" in all_right and "none" in all_right


tests = [v for n, v in list(globals().items()) if n.startswith("test_")]
for t in tests:
    t()
print(f"{len(tests)}/{len(tests)} audit tests pass")
