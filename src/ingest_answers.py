"""Review-sheet answers -> corrections, and the checks a pull request on the knowledge repository must pass.

  python src/ingest_answers.py Eindhoven              dry run: what each answer in the sheet would become
  python src/ingest_answers.py Eindhoven --write      append the accepted ones to the gemeente's corrections.json
  ... --lang nl --en "Banstraat=organist"             the language of the descriptions, and the English where it is not
  python src/ingest_answers.py --validate-changed origin/main
                                                      check the sheets and corrections (and the layer made from them) changed since that ref (what the knowledge repository's
                                                      pull-request workflow runs; needs only the knowledge checkout)

What an answer can be (typed in the "Your answer" column, free text):
  `Jan Ban, organist`                  a namesake: the name, then what we know about them. Accepted for a street the sheet reads as a person.
  `Jan Ban, organist https://...`      the same with a source link
  `probably Jan Ban` / `waarschijnlijk` a guess: reported, never applied
  `wrong: a plant` / `fout: ...`       our reading is wrong: reported for a maintainer, who decides what it is instead
  `no idea` / `weet ik niet`           nothing to apply

Answers may be Dutch, English or Frisian. A description is only applied once the maintainer says which language it is in (`--lang`); Dutch or
Frisian needs their English (`--en`), and the entry records that the English was written from it (text_origin.py).

An accepted answer becomes a correction (the strongest layer) with the answer and its source in `reason` and `source_url`. Corrections are tier 2
at most: a contributor's source makes the entry checkable, it does not make it tier 1 (tier 1 comes from Wikidata or an OpenStreetMap etymology tag).
Confidence is 0.8 with a source link and 0.7 without. Unsourced names are marked as local knowledge, unverified."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass

import config
import gemeenten as gem
import knowledge
import localized
import review_sheet as RS
import text_origin
from overrides import FIELDS
from rules.corrections import override_for

# Answers come in Dutch, English or Frisian. These lists cannot be complete: the maintainer reads the dry run.
_END = r"(?![\w'’])"
_SEP = r"\s*[:=,.;-]?\s*"
WRONG = re.compile(r"^\s*(wrong|fout|onjuist|verkeerd|klopt niet|niet juist|niet|ferkeard|klopt net|net goed|net)" + _END + _SEP, re.I)
GUESS = re.compile(r"^\s*(probably|likely|maybe|perhaps|i think|waarschijnlijk|misschien|mogelijk|wellicht|vermoedelijk|volgens mij|ik denk(?: dat)?|denk(?: ik)?"
                   r"|wierskynlik|mooglik|miskien|faaks|ik tink|tink(?: ik)?)" + _END + _SEP, re.I)
NOTHING = re.compile(r"^\s*(?:i )?(don'?t know|no idea|unknown|weet (?:ik |ik het |het )?niet|ik weet (?:het )?niet|geen idee|onbekend"
                     r"|ik wit (?:it )?net|wit (?:ik )?(?:it )?net|gjin idee|[uû]nbekend)\s*(?:[.,;!?].*)?$", re.I)
LEAD_IN = re.compile(r"^\s*(named (?:after|for)|(?:is )?(?:vernoemd|genoemd) (?:naar|na)|dit is|(?:is )?(?:ferneamd|neamd) nei)" + _END + _SEP, re.I)
URL = re.compile(r"https?://[^\s<>)\]]+")
GENERIC = {"specific", "unspecified_individual", "other", "person", None, ""}
CATEGORIES = ("person", "place", "thing")
WITHDRAWN = "unresolved"      # a correction may also say that the present answer is wrong and nothing is known instead


@dataclass
class Answer:
    raw: str
    kind: str                 # namesake | guess | wrong | nothing | unclear
    name: str = ""
    description: str = ""
    url: str = ""


def parse(text: str, street: str = "") -> Answer:
    """Read one free-text answer. A leading `Street =` (as in the sheet's example) is ignored."""
    raw = (text or "").strip()
    t = raw
    if street and t.lower().startswith(street.lower()):
        t = re.sub(r"^\s*[=:\-]\s*", "", t[len(street):])
    m = URL.search(t)
    url = m.group(0).rstrip(".,;") if m else ""
    t = URL.sub("", t).strip(" ,;()[]")
    if NOTHING.match(t):
        return Answer(raw, "nothing", url=url)
    if WRONG.match(t):
        return Answer(raw, "wrong", description=WRONG.sub("", t, count=1).strip())
    kind = "namesake"
    if GUESS.match(t) or t.endswith("?"):
        kind, t = "guess", GUESS.sub("", t, count=1).rstrip("?").strip()
    t = LEAD_IN.sub("", t, count=1)
    name, _, rest = t.partition(",")
    name, rest = name.strip(" ."), rest.strip()
    if not re.search(r"[^\W\d_]{2}", name):
        return Answer(raw, "unclear", url=url)
    return Answer(raw, kind, name, rest, url)


def person_rows(rows: list[dict], code: str) -> dict[str, dict]:
    """street -> record, for the streets the sheet reads as a person with no namesake (the ones a namesake answer applies to)."""
    return {r["street"]: r for items in RS.candidates(rows, code).values() for r in items}


def correction(code: str, street: str, row: dict, a: Answer, lang: str = "en", english: str = "") -> dict:
    """`lang` is the language the description was written in; `english` is the maintainer's English for it (required unless `lang` is en)."""
    sub = row.get("subcategory")
    description = None
    if a.description:
        description = {"en": english or a.description}
        if lang != "en":
            description[lang] = a.description
    entry = {"gemeente": gem.name_of(code), "street": street, "category": "person", "subcategory": sub if sub not in GENERIC else "other",
            "entity_label": a.name, "entity_description": description, "confidence": 0.8 if a.url else 0.7,
            "reason": localized.dump(f"review sheet answer: {a.raw} ({'source given' if a.url else 'local knowledge, unverified'})"),
            **({"source_url": a.url} if a.url else {})}
    if description and not a.url:
        entry["source_lang"] = lang      # the answer itself is the source; with a link, the linked page's language is not known
    if description and lang != "en":
        text_origin.stamp(entry, "en", lang)
    return entry


def triage(code: str, rows: list[dict], text: str, corrected: set[str], langs: dict | None = None, english: dict | None = None) -> list[tuple]:
    """(street, answer, outcome, correction or None) for every answer in a sheet's text. outcome: `accept` or why not.
    `langs`: {street, or "" for every other street: language of its description}; `english`: {street: English for its description}."""
    langs, english = langs or {}, english or {}
    asked = RS.placements(text)
    people = person_rows(rows, code)
    out = []
    for street, raw in sorted(RS.parse_answers(text).items()):
        a = parse(raw, street)
        if street not in asked:
            out.append((street, a, "skip: not asked about on the sheet (an old answer)", None))
        elif street in corrected:
            out.append((street, a, "skip: already has a correction", None))
        elif a.kind == "nothing":
            out.append((street, a, "skip: the answer says they do not know", None))
        elif a.kind == "unclear":
            out.append((street, a, "ask: could not read a name from the answer", None))
        elif a.kind == "wrong":
            out.append((street, a, "maintainer: the contributor says our reading is wrong", None))
        elif a.kind == "guess":
            out.append((street, a, "skip: a guess; needs a second indication", None))
        elif street not in people:
            out.append((street, a, "maintainer: not a person-with-no-namesake street, so what the answer names (person, place, thing) is a judgement", None))
        else:
            lang = langs.get(street, langs.get("", "")) if a.description else "en"
            en = english.get(street, "")
            if not lang:
                out.append((street, a, f"ask: which language is the description in? --lang '{street}=nl' (en, nl or fy)", None))
            elif lang != "en" and not en:
                out.append((street, a, f"ask: give the description in English: --en '{street}=...'", None))
            else:
                out.append((street, a, "accept", correction(code, street, people[street], a, lang, en)))
    return out


def ingest(name: str, write: bool, langs: dict | None = None, english: dict | None = None) -> int:
    code = gem.code_of(name)
    path = RS.sheet_path(code)
    if not path.exists():
        sys.exit(f"no review sheet for {gem.name_of(code)} at {path}")
    import json as _json
    rows = _json.loads((config.ENRICHED / "streets_final.json").read_text())
    cpath = knowledge.gemeente_dir(code) / "corrections.json"
    data = knowledge.read_json(cpath, {"corrections": []})
    results = triage(code, rows, path.read_text(), {c["street"] for c in data["corrections"]}, langs, english)
    new = [c for *_, c in results if c]
    for street, a, outcome, c in results:
        print(f"{street:32} {outcome}\n{'':32} answer: {a.raw[:100]}" + (f"\n{'':32} -> {c['entity_label']} ({c['subcategory']}), confidence {c['confidence']}" if c else ""))
    print(f"\n{len(new)} of {len(results)} answers accepted for {gem.name_of(code)}.")
    if write and new:
        data["corrections"].extend(new)
        knowledge.write_json(cpath, data)
        print(f"appended to {cpath.relative_to(config.KNOWLEDGE)}. Next: rules/run.py --apply corrections, pipeline.py rebuild, review_sheet.py {gem.name_of(code)}; "
              "commit corrections.json, the regenerated overrides and the sheet together.")
    elif new:
        print("dry run: add --write to append them to corrections.json")
    return 0


# --- checks for a pull request on the knowledge repository (no build needed) -------------------------------------------------------------------

def check_sheet(base: str, head: str) -> tuple[list[str], list[str]]:
    """(errors, notes) for a changed sheet. Everything except the answer cells must be as it was: headings (they are the links' anchors), tables,
    streets, order, prose. An answer must be readable."""
    import difflib
    errors, notes = [], []
    if not base.strip():
        return errors, ["a new sheet: not compared with a previous one"]
    nb, nh = RS.normalise(base).splitlines(), RS.normalise(head).splitlines()
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, nb, nh, autojunk=False).get_opcodes():
        if tag == "equal":
            continue
        was, now = " / ".join(nb[i1:i2])[:100], " / ".join(nh[j1:j2])[:100]
        what = {"replace": "changed", "delete": "removed", "insert": "added"}[tag]
        errors.append(f"line {j1 + 1}: {what} outside the answer column (was: {was or '-'}; now: {now or '-'}). Sheets are generated; only the answers are yours to edit")
        if len(errors) >= 10:
            errors.append("... and more")
            break
    for n, street in RS.malformed(head):
        errors.append(f"line {n} ({street}): wrong number of columns (an answer cannot contain '|')")
    old, new = RS.parse_answers(base), RS.parse_answers(head)
    known = {c[0] for _, c, _ in RS.table_rows(base)}
    for street, raw in sorted(new.items()):
        if old.get(street) == raw or street not in known:
            continue
        a = parse(raw, street)
        if a.kind == "unclear":
            errors.append(f"{street}: could not read a name from the answer: {raw!r}")
        elif a.kind == "wrong":
            notes.append(f"{street}: marked as wrong ({a.description or 'no reason given'}); a maintainer decides what it is instead")
        elif a.kind == "guess":
            notes.append(f"{street}: a guess ({a.name}); it will not be applied without a second indication")
        elif a.kind == "nothing":
            notes.append(f"{street}: the answer says they do not know; nothing to apply")
        elif not a.url:
            notes.append(f"{street}: no source link; it will be recorded as local knowledge, unverified (tier 2)")
    return errors, notes


def check_corrections(text: str) -> list[str]:
    errors = []
    try:
        entries = json.loads(text).get("corrections", [])
    except Exception as e:
        return [f"not valid JSON: {e}"]
    for i, e in enumerate(entries, 1):
        who = f"entry {i} ({e.get('street', '?')})"
        for field in ("gemeente", "street", "category", "reason"):
            if not e.get(field):
                errors.append(f"{who}: missing {field}")
        if e.get("category") and e["category"] not in (*CATEGORIES, WITHDRAWN):
            errors.append(f"{who}: category must be one of {', '.join((*CATEGORIES, WITHDRAWN))}")
        if e.get("category") == WITHDRAWN and (e.get("entity_label") or e.get("subcategory") or e.get("from_osm")):
            errors.append(f"{who}: an '{WITHDRAWN}' correction withdraws a wrong answer, so it cannot have a name, a subcategory or from_osm")
        for field in ("entity_description", "reason"):
            errors += [f"{who}: {field}: {x}" for x in localized.errors(e.get(field))]
        errors += [f"{who}: {x}" for x in text_origin.errors(e)]
        c = e.get("confidence")
        if c is not None and not (isinstance(c, (int, float)) and 0 <= c <= 1):
            errors.append(f"{who}: confidence must be between 0 and 1")
        if not e.get("from_osm") and e.get("category") == "person" and not e.get("entity_label") and not e.get("subcategory"):
            errors.append(f"{who}: a person correction needs a subcategory or an entity_label")
    return errors


def check_names(text: str) -> list[str]:
    """global/namesake_names.json: {category: {English name: {"nl": ..., "fy": ...}}}. The English name is the key, so only translations are stored."""
    try:
        data = json.loads(text)
        entries = [(c, name, value) for c, names in data.items() for name, value in names.items()]
    except (ValueError, AttributeError) as e:
        return [f"not a JSON object of categories holding names: {e}"]
    errors = [f"unknown category {c!r}" for c in data if c not in CATEGORIES]
    for c, name, value in entries:
        if not (isinstance(value, dict) and value and all(k in localized.OPTIONAL and isinstance(v, str) and v for k, v in value.items())):
            errors.append(f"{c} {name!r}: must be an object with non-empty text under {' or '.join(map(repr, localized.OPTIONAL))}")
    return errors[:10]


def check_descriptions(text: str) -> list[str]:
    """global/description_translations.json: {namesake: {English description: {"nl": ..., "wikidata": "Q..."}}}."""
    try:
        entries = [(name, en, v) for name, texts in json.loads(text).items() for en, v in texts.items()]
    except (ValueError, AttributeError) as e:
        return [f"not a JSON object of namesakes holding descriptions: {e}"]
    errors = []
    for name, en, v in entries:
        if not (isinstance(v, dict) and set(v) <= {*localized.OPTIONAL, "wikidata"} and any(k in v for k in localized.OPTIONAL)
                and all(isinstance(x, str) and x for x in v.values()) and re.fullmatch(r"Q\d+", v.get("wikidata", "Q1"))):
            errors.append(f"{name!r} {en!r}: must be an object with non-empty text under {' or '.join(map(repr, localized.OPTIONAL))}, and optionally 'wikidata'")
    return errors[:10]


def check_theme_translations(text: str) -> list[str]:
    """global/theme_translations.json: {English hand-written buurt theme: {"nl": ...}}."""
    try:
        entries = list(json.loads(text).items())
    except (ValueError, AttributeError) as e:
        return [f"not a JSON object of themes: {e}"]
    return [f"{en!r}: must be an object with non-empty text under {' or '.join(map(repr, localized.OPTIONAL))}" for en, v in entries
            if not (isinstance(v, dict) and v and all(k in localized.OPTIONAL and isinstance(x, str) and x for k, x in v.items()))][:10]


def check_layer(source: str, layer: str, base: str) -> list[str]:
    """A gemeente's overrides/corrections.json (`layer`, what the build reads) must be what its corrections.json (`source`) now gives.
    `base` is corrections.json before the pull request: a new or changed correction must be in the layer; an old one may be missing,
    because a street that has left the data has no layer entry."""
    try:
        src = {e["street"]: e for e in json.loads(source or "{}").get("corrections", [])}
        got = {e["street"]: e for e in json.loads(layer or "{}").get("overrides", [])}
        old = {e["street"]: e for e in json.loads(base or "{}").get("corrections", [])}
        want = {s: asdict(override_for({**e, "entity_description": localized.load(e.get("entity_description")),
                                        "reason": localized.load(e["reason"])})) for s, e in src.items()}
    except (ValueError, KeyError, TypeError, AttributeError):
        return ["cannot compare with corrections.json: one of the two files is malformed"]
    view = lambda v: (localized.load(v), localized.translations(localized.load(v)))
    errors = []
    for street, e in src.items():
        if street not in got:
            if old.get(street) != e:
                errors.append(f"{street}: corrected but not here (if the map has no such street, check the spelling)")
            continue
        from_osm = ("entity_label", "entity_description", "source", "source_url") if e.get("from_osm") else ()   # taken from OSM data
        differ = [f for f in FIELDS if f not in from_osm and view(got[street].get(f)) != view(want[street].get(f))]
        if differ:
            errors.append(f"{street}: {', '.join(differ)} differs from corrections.json")
    errors += [f"{street}: no longer in corrections.json" for street in got if street not in src]
    if errors:
        more = [f"... and {len(errors) - 10} more"] if len(errors) > 10 else []
        errors = errors[:10] + more + ["out of date: run `python src/rules/run.py --apply corrections` in the code repository and commit the result"]
    return errors


def stale_notes(text: str) -> list[str]:
    """One note per correction with a translation whose original has changed (text_origin.py); nothing for a file with errors."""
    if check_corrections(text):
        return []
    out = [f"{e['street']}: out of date: {', '.join(w)}" for e in json.loads(text).get("corrections", []) if (w := text_origin.stale(e))]
    return out[:10] + ([f"... and {len(out) - 10} more (python src/text_origin.py stale)"] if len(out) > 10 else [])


def git(*args) -> str:
    return subprocess.run(["git", "-C", str(config.KNOWLEDGE), *args], capture_output=True, text=True, check=True).stdout


def validate_changed(ref: str) -> int:
    changed = git("diff", "--name-only", "--diff-filter=AM", f"{ref}...HEAD").split()
    base_commit = git("merge-base", ref, "HEAD").strip()

    def before(f: str) -> str:
        try:
            return git("show", f"{base_commit}:{f}")
        except subprocess.CalledProcessError:
            return ""

    def now(f: str) -> str:
        p = config.KNOWLEDGE / f
        return p.read_text() if p.exists() else ""

    results = []   # (file, errors, notes)
    for f in changed:
        if f.endswith("/REVIEW.md"):
            results.append((f, *check_sheet(before(f), now(f))))
        elif f == "global/namesake_names.json":
            results.append((f, check_names(now(f)), []))
        elif f == "global/description_translations.json":
            results.append((f, check_descriptions(now(f)), []))
        elif f == "global/theme_translations.json":
            results.append((f, check_theme_translations(now(f)), []))
        elif f.endswith("/corrections.json") and not f.endswith("/overrides/corrections.json"):
            results.append((f, check_corrections(now(f)), stale_notes(now(f))))
    # the layer the build reads, for every gemeente whose corrections or layer changed (a deleted file counts too)
    touched = git("diff", "--name-only", f"{ref}...HEAD", "--", "gemeenten/*corrections.json").split()
    for d in sorted({f.removesuffix("/corrections.json").removesuffix("/overrides") for f in touched}):
        errors = check_layer(now(f"{d}/corrections.json"), now(f"{d}/overrides/corrections.json"), before(f"{d}/corrections.json"))
        results.append((f"{d}/overrides/corrections.json", errors, []))
    for f, errors, notes in results:
        for n in notes:
            print(f"::notice file={f}::{n}")
        for e in errors:
            print(f"::error file={f}::{e}")
        print(f"{f}: {len(errors)} errors, {len(notes)} notes")
    return 1 if any(errors for _, errors, _ in results) else 0


def main(args):
    if "--validate-changed" in args:
        return validate_changed(args[args.index("--validate-changed") + 1])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gemeente")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--lang", action="append", default=[], metavar="[STREET=]CODE", help="the language of a description (without STREET: of all others)")
    ap.add_argument("--en", action="append", default=[], metavar="STREET=TEXT", help="the English for a description")
    opts = ap.parse_args(args)
    langs = dict(v.rsplit("=", 1) if "=" in v else ("", v) for v in opts.lang)
    if bad := sorted(set(langs.values()) - set(localized.LANGUAGES)):
        ap.error(f"--lang: unknown language {', '.join(bad)} (use {', '.join(localized.LANGUAGES)})")
    if any("=" not in v for v in opts.en):
        ap.error("--en needs STREET=TEXT")
    return ingest(opts.gemeente, opts.write, langs, dict(v.split("=", 1) for v in opts.en))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
