"""Review-sheet answers -> corrections, and the pull-request checks.
Run with: .venv/bin/python tests/test_ingest.py"""
import json
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import _need_knowledge  # noqa: F401
import ingest_answers as I
import review_sheet as RS


def _row(street, sub="musician_composer"):
    return {"gemeente_code": "GM0772", "street": street, "buurt": "B", "category": "person", "subcategory": sub, "evidence_tier": 3,
            "entity_label": None, "buurt_theme": "Composers", "source": "claude_knowledge"}


def _sheet(rows, answers):
    return RS.render("Eindhoven", RS.candidates(rows, "GM0772"), {}, [], answers)


def test_parse():
    a = I.parse("Jan Ban, organist https://nl.wikipedia.org/wiki/Jan_Ban.")
    assert (a.kind, a.name, a.description, a.url) == ("namesake", "Jan Ban", "organist", "https://nl.wikipedia.org/wiki/Jan_Ban")
    assert I.parse("Banstraat = Jan Ban, organist", "Banstraat").name == "Jan Ban"
    assert I.parse("waarschijnlijk Jan Ban, organist").kind == "guess" and I.parse("Jan Ban?").kind == "guess"
    w = I.parse("fout: dit is een plant")
    assert w.kind == "wrong" and w.description == "dit is een plant" and I.parse("wrong, a plant").kind == "wrong"
    assert I.parse("???").kind == "unclear" and I.parse("").kind == "unclear"


def test_triage_accepts_only_what_it_can_stand_behind():
    rows = [_row("Banstraat"), _row("Cortstraat"), _row("Dorpstraat"), _row("Eikenlaan"), _row("Fokstraat")]
    answers = {"Banstraat": "Jan Ban, organist", "Cortstraat": "probably Piet Cort", "Dorpstraat": "wrong: a village",
               "Eikenlaan": "Eik, schilder https://www.wikidata.org/wiki/Q1", "Oudstraat": "Jan Oud"}
    res = {s: (o, c) for s, a, o, c in I.triage("GM0772", rows, _sheet(rows, answers), corrected={"Eikenlaan"}, langs={"": "en"})}
    assert res["Banstraat"][0] == "accept"
    c = res["Banstraat"][1]
    assert (c["category"], c["subcategory"], c["entity_label"], c["confidence"]) == ("person", "musician_composer", "Jan Ban", 0.7)
    assert "unverified" in c["reason"]["en"] and "source_url" not in c                        # no link: local knowledge, tier 2 at most
    assert res["Cortstraat"][0].startswith("skip: a guess") and res["Dorpstraat"][0].startswith("maintainer")
    assert res["Eikenlaan"][0] == "skip: already has a correction"
    assert res["Oudstraat"][0].startswith("skip: not asked")                           # an answer for a street the sheet no longer lists
    assert "Fokstraat" not in res                                                       # unanswered


def test_a_source_link_is_recorded_but_stays_a_correction():
    rows = [_row("Banstraat", sub="specific")]
    (_, _, outcome, c), = I.triage("GM0772", rows, _sheet(rows, {"Banstraat": "Jan Ban, organist https://www.wikidata.org/wiki/Q9"}), set(), {"": "en"})
    assert outcome == "accept" and c["source_url"].endswith("Q9") and c["confidence"] == 0.8 and c["subcategory"] == "other"


def test_pull_request_check_allows_only_answers():
    rows = [_row("Banstraat"), _row("Cortstraat")]
    base = _sheet(rows, {})
    good = base.replace("| Banstraat | musician composer | 3 |  | |", "| Banstraat | musician composer | 3 |  | Jan Ban, organist |")
    assert good != base and I.check_sheet(base, good) == ([], ["Banstraat: no source link; it will be recorded as local knowledge, unverified (tier 2)"])
    assert I.check_sheet(base, good.replace("\n", "\r\n"))[0] == []                      # line endings do not matter
    def bad(head, *words):
        errs = I.check_sheet(base, head)[0]
        assert errs and all(any(w in e for e in errs) for w in words), (errs, words)
    bad(good.replace("| Cortstraat | musician composer |", "| Cortstraat | painter |"), "outside the answer column", "Cortstraat")
    bad(good.replace("| Cortstraat | musician composer | 3 |  | |\n", ""), "removed")
    bad(good + "| Nieuwstraat | x | 3 |  | iets |\n", "added")
    bad(good.replace("| Banstraat |", "| Banstrat |"), "Banstrat")                       # a respelled street
    bad(good.replace("### B (Eindhoven)", "### Bb (Eindhoven)"), "outside the answer column")   # a heading is an anchor
    bad(good.replace("|---|---|---|---|---|", "|---|---|---|---|"), "outside the answer column")   # a butchered separator
    bad(good.replace("Streets read", "Strets read").replace("Welkom", "Hallo"), "outside the answer column")
    bad(good.replace("| Cortstraat | musician composer | 3 |  | |", "| Cortstraat | musician composer | 3 | | |  | x |"), "columns")
    bad(base.replace("| Banstraat | musician composer | 3 |  | |", "| Banstraat | musician composer | 3 |  | 12 |"), "could not read")


def test_a_row_that_lost_a_cell_gives_no_answer():
    rows = [_row("Banstraat")]
    text = _sheet(rows, {}).replace("| Banstraat | musician composer | 3 |  | |", "| Banstraat | musician composer | 3 | wrong column |")
    assert RS.parse_answers(text) == {} and RS.malformed(text)[0][1] == "Banstraat"        # not read as the answer "wrong column"
    stray = _sheet(rows, {}) + "\n| Banstraat | musician composer | 3 |  | stiekem |\n"
    assert RS.parse_answers(stray) == {}                                                    # a row outside any table is not an answer
    assert I.check_sheet(_sheet(rows, {}), stray)[0]                                         # and the check refuses it


def test_corrections_checked():
    ok = {"corrections": [{"gemeente": "G", "street": "S", "category": "person", "subcategory": "writer_poet", "entity_label": "X", "confidence": 0.7, "reason": "r"}]}
    assert I.check_corrections(json.dumps(ok)) == []
    bad = {"corrections": [{"gemeente": "G", "street": "S", "category": "animal", "confidence": 2}]}
    errs = I.check_corrections(json.dumps(bad))
    assert any("missing reason" in e for e in errs) and any("category must" in e for e in errs) and any("confidence" in e for e in errs)
    assert I.check_corrections("{nope")[0].startswith("not valid JSON")


def test_namesake_names_checked():
    assert I.check_names(json.dumps({"thing": {"Birch": {"nl": "Berk", "fy": "Bjirk"}}})) == []
    for bad in ({"tree": {"Birch": {"nl": "Berk"}}}, {"thing": {"Birch": "Berk"}}, {"thing": {"Birch": {"en": "Birch"}}}, {"thing": {"Birch": {"nl": ""}}}, []):
        assert I.check_names(json.dumps(bad)), bad
    assert I.check_names("{nope")


def test_fetched_descriptions_checked():
    assert I.check_descriptions(json.dumps({"Bach": {"German composer": {"nl": "Duits componist", "wikidata": "Q1339"}}})) == []
    for bad in ({"Bach": {"x": "y"}}, {"Bach": {"x": {"wikidata": "Q1"}}}, {"Bach": {"x": {"nl": ""}}}, {"Bach": {"x": {"nl": "y", "wikidata": "1339"}}}, []):
        assert I.check_descriptions(json.dumps(bad)), bad
    assert I.check_descriptions("{nope")


def test_theme_translations_checked():
    assert I.check_theme_translations(json.dumps({"Composers": {"nl": "Componisten"}})) == []
    for bad in ({"x": {}}, {"x": {"nl": ""}}, {"x": {"de": "y"}}, {"x": "y"}, []):
        assert I.check_theme_translations(json.dumps(bad)), bad
    assert I.check_theme_translations("{nope")


def test_the_layer_must_match_the_corrections():
    entry = {"gemeente": "G", "street": "S", "category": "person", "subcategory": "writer_poet", "entity_label": "X",
             "entity_description": {"en": "poet", "nl": "dichter"}, "confidence": 0.9, "reason": {"en": "r", "nl": "reden"}}
    layer = {"gemeente": "G", "street": "S", "category": "person", "subcategory": "writer_poet", "entity_label": "X",
             "entity_description": {"en": "poet", "nl": "dichter"}, "confidence": 0.9, "source": "claude_knowledge", "source_url": None,
             "notes": {"en": "Reviewed correction: r", "nl": "Reviewed correction: reden"}}
    src = lambda *e: json.dumps({"corrections": list(e)})
    got = lambda *e: json.dumps({"layer": "corrections", "overrides": list(e)})
    assert I.check_layer(src(entry), got(layer), "") == []
    stale = {**layer, "entity_description": {"en": "poet"}, "notes": "Reviewed correction: r"}     # translated, not regenerated
    errs = I.check_layer(src(entry), got(stale), src(entry))
    assert "entity_description, notes differs" in errs[0] and "--apply corrections" in errs[-1]
    assert "corrected but not here" in I.check_layer(src(entry), got(), "")[0]
    assert I.check_layer(src(entry), got(), src(entry)) == []                                       # unchanged, street left the data
    assert "no longer in corrections.json" in I.check_layer(src(), got(layer), src(entry))[0]
    from_osm = {**entry, "from_osm": True}
    assert I.check_layer(src(from_osm), got({**layer, "entity_label": "from OSM", "source": "osm_etymology"}), "") == []


def test_a_translation_remembers_what_it_was_written_from():
    import text_origin as T
    e = {"gemeente": "G", "street": "S", "category": "thing", "source_lang": "nl",
         "entity_description": {"en": "poet", "nl": "dichter"}, "reason": {"en": "r", "nl": "reden"}}
    text = lambda: json.dumps({"corrections": [e]})
    assert T.stamp(e, "nl", "en") and I.check_corrections(text()) == [] and I.stale_notes(text()) == []
    e["entity_description"]["en"] = "writer"
    assert I.stale_notes(text()) == ["S: out of date: entity_description.nl (from en)"]
    assert not T.stamp(e, "nl", "en") and T.stale(e)                                   # a bulk stamp does not hide it
    assert T.stamp(e, "nl", "en", restamp=True) and T.stale(e) == []
    T.stamp(e, "en", "nl")                                                             # the direction can turn round
    assert "nl" not in e["text_from"]["entity_description"] and T.errors(e) == []
    for bad in ({"source_lang": "Dutch"}, {"text_from": {"street": {}}}, {"text_from": {"reason": {"fy": {"lang": "en", "hash": "0" * 8}}}}):
        assert T.errors({**e, **bad}), bad


def test_dutch_and_frisian_answers():
    kind = lambda a: I.parse(a).kind
    for a in ("mooglik Jan Ban", "wierskynlik Jan Ban", "wellicht Jan Ban", "ik denk Jan Ban", "I think Jan Ban"):
        assert (kind(a), I.parse(a).name) == ("guess", "Jan Ban"), a
    for a in ("ferkeard: in plant", "verkeerd, het is een boom", "klopt net", "fout: een plant"):
        assert kind(a) == "wrong", a
    for a in ("Weet ik niet", "Geen idee", "geen idee, sorry", "ik wit it net", "unknown"):
        assert kind(a) == "nothing", a
    for a in ("Neamd nei Jan Ban", "Vernoemd naar Jan Ban, organist", "named after Jan Ban"):
        assert I.parse(a).name == "Jan Ban", a
    for name in ("Denker", "Foutman", "Netty Ban", "Tinka Ban", "Nietzsche"):
        assert (kind(name), I.parse(name).name) == ("namesake", name), name


def test_a_description_needs_its_language():
    rows = [_row("Banstraat")]
    text = _sheet(rows, {"Banstraat": "Jan Ban, skriuwer út Snits"})
    run = lambda **kw: I.triage("GM0772", rows, text, set(), **kw)[0]
    assert run()[2].startswith("ask: which language")
    assert run(langs={"": "fy"})[2].startswith("ask: give the description in English")
    c = run(langs={"Banstraat": "fy"}, english={"Banstraat": "writer from Sneek"})[3]
    assert c["entity_description"] == {"en": "writer from Sneek", "fy": "skriuwer út Snits"} and c["source_lang"] == "fy"
    assert c["text_from"]["entity_description"]["en"]["lang"] == "fy" and I.check_corrections(json.dumps({"corrections": [c]})) == []
    assert run(langs={"": "en"})[3]["entity_description"] == {"en": "skriuwer út Snits"}


def test_a_correction_may_withdraw_an_answer_without_replacing_it():
    def errors(**extra):
        entry = {"gemeente": "G", "street": "Hefveld", "category": "unresolved", "reason": "the match does not fit", **extra}
        return I.check_corrections(json.dumps({"corrections": [entry]}))
    assert errors() == [] and errors(entity_label=None, subcategory=None) == []
    for extra in ({"entity_label": "Hef"}, {"subcategory": "writer_poet"}, {"from_osm": True}):
        assert any("withdraws" in e for e in errors(**extra)), extra


def test_a_settled_answer_leaves_the_sheet():
    rows = [_row("Cortstraat")]
    gone = RS.render("Eindhoven", RS.candidates(rows, "GM0772"), {}, [], {"Banstraat": "Jan Ban"}, settled={"Banstraat"})
    kept = RS.render("Eindhoven", RS.candidates(rows, "GM0772"), {}, [], {"Banstraat": "Jan Ban"})
    assert "Banstraat" not in gone and "Banstraat" in kept          # once in corrections.json, an answer no longer needs keeping


if __name__ == "__main__":
    fails = 0
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for n, f in tests:
        try:
            f(); print("ok  ", n)
        except Exception:
            fails += 1; print("FAIL", n); traceback.print_exc()
    print(f"{len(tests) - fails}/{len(tests)} ingest tests pass")
    sys.exit(1 if fails else 0)
