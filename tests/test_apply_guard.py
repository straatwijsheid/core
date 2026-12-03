"""The guard on `rules/run.py --apply` (straatwijsheid#83): effects.compare and the in-memory layer overlay. Run: .venv/bin/python tests/test_apply_guard.py"""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import overrides as O
from rules import effects
from test_overrides import CODE, Tmp, entry


def row(street, cat="person", sub="other", label=None, tier=5, g="G"):
    return {"gemeente_code": CODE, "gemeente": g, "street": street, "category": cat, "subcategory": sub, "entity_label": label, "evidence_tier": tier}


def test_only_a_better_tier_is_accepted_without_review():
    before = [row("gains", "unresolved", None, None, 5), row("lost", "person", "other", "Anna", 2), row("replaced", "person", "other", "Anna", 2),
              row("recategorised", "thing", "flora", "Oak", 2), row("same", "person", "other", "Bram", 2), row("unmoved", "person", "other", None, 3)]
    after = [row("gains", "person", "other", "Cor", 2), row("lost", "person", "other", None, 3), row("replaced", "person", "other", "Dirk", 2),
             row("recategorised", "place", "local_landscape_feature", "Oak", 2), row("same", "person", "other", "Bram", 2), row("unmoved", "person", "other", None, 3)]
    e = effects.compare(before, after)
    assert (e.improved, e.changed, e.worse, e.lost) == (1, 2, 1, 1), e
    assert e.risky == 3 and e.total == 4
    assert {x[0] for x in e.examples} == {"changed", "worse"}
    assert not effects.compare(before, before).total and not effects.compare(before, before).risky
    assert "no street changes" in effects.Effect().line() and "1 better tier" in e.line() and "1 lose their name" in e.line()
    only_better = effects.compare([row("a", tier=5)], [row("a", "person", "other", "X", 2), row("new street", tier=1)])
    assert only_better.risky == 0 and only_better.improved == 1                       # a street that is not in `before` is ignored


def test_one_layer_repairing_another_leaves_no_net_effect():
    start = [row("a", "person", "other", "A", 2)]
    worse = [row("a", "person", "other", None, 3)]
    assert effects.compare(start, worse).worse == 1 and effects.compare(worse, start).improved == 1
    assert not effects.compare(start, start).total                  # the guard compares the end state with the start, not step by step


def test_examples_are_capped_per_kind():
    before = [row(f"s{i}", "person", "other", "A", 2) for i in range(30)]
    after = [row(f"s{i}", "person", "other", "B", 2) for i in range(30)]
    e = effects.compare(before, after)
    assert e.changed == 30 and len(e.examples) == effects.SHOWN


def test_pending_layers_are_read_from_memory_and_nothing_is_written():
    with Tmp():
        O.write_layer("legacy_hand", [entry("A", "hand"), entry("B", "hand")])
        O.write_layer("vocabulary", [entry("A", "vocab")])
        files = sorted(p.name for p in Path(O.layer_files("vocabulary")[0].parent).iterdir())
        with O.pending({"vocabulary": [entry("B", "new")], "species": [entry("C", "new")]}):
            assert [o["street"] for o in O.load_layer("vocabulary")] == ["B"]
            assert [o["street"] for o in O.load_layer("vocabulary", disk=True)] == ["A"]    # the diff against the disk layer still reads the disk
            m = O.merged()
            assert m[(CODE, "A")]["entity_label"] == "hand" and m[(CODE, "B")]["entity_label"] == "new" and (CODE, "C") in m
            with O.pending({"vocabulary": []}):                                              # nested what-ifs, restored on exit
                assert O.load_layer("vocabulary") == [] and [o["street"] for o in O.load_layer("species")] == ["C"]
            assert [o["street"] for o in O.load_layer("vocabulary")] == ["B"]
        assert [o["street"] for o in O.load_layer("vocabulary")] == ["A"] and not O.load_layer("species")
        assert sorted(p.name for p in Path(O.layer_files("vocabulary")[0].parent).iterdir()) == files
        try:
            with O.pending({"vocabulary": []}):
                raise RuntimeError
        except RuntimeError:
            pass
        assert [o["street"] for o in O.load_layer("vocabulary")] == ["A"]                     # restored after an error too


def test_append_only_layers_are_the_data_relative_rules_and_never_the_external_ones():
    for n in ("name_resolver", "same_name_harmonise", "theme_forced_name_fit", "unconfirmed_match", "osm_etymology", "vocabulary"):
        assert n in O.APPEND_ONLY, n
    for n in ("osm_places", "hamlet_names", "corrections", "wikidata_place_review", *O.FROZEN):
        assert n not in O.APPEND_ONLY, n
    assert set(O.APPEND_ONLY) <= set(O.PRECEDENCE)


def test_an_append_only_layer_keeps_accepted_entries_and_adds_only_new_streets():
    assert "name_resolver" in O.APPEND_ONLY and "name_resolver" in O.PRECEDENCE
    accepted = [dict(entry("A", "Anna"), notes="5 streets, score 0.56"), entry("B", None)]
    proposed = [dict(entry("A", "Anna"), notes="4 streets, score 0.53"),      # same answer, other figures: not a difference, and not taken over
                entry("B", "Bram"),                                           # a different answer for an accepted street: kept as accepted
                entry("C", "Cor")]                                            # no accepted entry: added
    layer, added, differ = O.append_only(accepted, proposed)
    assert [o["street"] for o in layer] == ["A", "B", "C"] and added == 1 and differ == 1
    assert layer[0]["notes"] == "5 streets, score 0.56" and layer[1]["entity_label"] is None and layer[2]["entity_label"] == "Cor"
    assert layer[0] is not accepted[0]                                         # a copy: the caller's list is not shared
    assert O.append_only([], proposed)[1:] == (3, 0) and O.append_only(accepted, [])[1:] == (0, 0)
    assert O.append_only(accepted, [])[0] == accepted                         # nothing proposed: nothing lost (a plain regeneration would drop both)
    with Tmp():                                                                # and the guard sees the result as no change when nothing is new
        O.write_layer("name_resolver", accepted)
        layer, added, _ = O.append_only(O.load_layer("name_resolver", disk=True), [dict(entry("A", "Anna"), notes="other")])
        assert added == 0 and O.diff(O.load_layer("name_resolver", disk=True), layer)["changed"] == 0


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("ok  ", name)
            except Exception:
                failed += 1
                print("FAIL", name)
                traceback.print_exc()
    sys.exit(1 if failed else 0)
