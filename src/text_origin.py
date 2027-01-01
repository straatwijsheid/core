"""Which text a translation was written from, in corrections.json (straatwijsheid#152).

  source_lang   the language of the external source the facts come from (absent: there is none, or it is not known)
  text_from     {field: {language: {"lang": the language it was written from, "hash": fingerprint of that text then}}}
                for `entity_description` and `reason`. A language not listed was written directly from the source or our own research.

A translation is stale when the text it was made from has changed since. The pull-request check reports that as a notice.

  python src/text_origin.py stale                                  every stale translation in the knowledge checkout
  python src/text_origin.py stamp GEMEENTE nl --from en            record it for the gemeente's entries that have no record yet
  python src/text_origin.py stamp GEMEENTE nl --from en --street S   (re)record it for a street, after bringing its translation up to date"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys

import localized

FIELDS = ("entity_description", "reason")


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:8]


def texts(entry: dict, field: str) -> dict:
    """{language: text} of a stored field; a plain string is English."""
    v = entry.get(field)
    return v if isinstance(v, dict) else {localized.DEFAULT: v} if v else {}


def errors(entry: dict) -> list[str]:
    """What is wrong with the two fields of one entry."""
    out = []
    lang = entry.get("source_lang")
    if lang is not None and not (isinstance(lang, str) and re.fullmatch(r"[a-z]{2,3}", lang)):
        out.append("source_lang must be a language code such as 'nl'")
    record = entry.get("text_from")
    if record is None:
        return out
    if not (isinstance(record, dict) and all(isinstance(v, dict) for v in record.values())):
        return out + ["text_from must be an object of objects"]
    for field, by_lang in record.items():
        if field not in FIELDS:
            out.append(f"text_from: unknown field {field!r} (use {', '.join(FIELDS)})")
            continue
        have = texts(entry, field)
        for l, r in by_lang.items():
            who = f"text_from.{field}.{l}"
            if not (isinstance(r, dict) and set(r) == {"lang", "hash"} and re.fullmatch(r"[0-9a-f]{8}", str(r.get("hash")))):
                out.append(f"{who} must be {{\"lang\": ..., \"hash\": 8 hex characters}}")
            elif l not in have or r["lang"] not in have or l == r["lang"]:
                out.append(f"{who}: needs a '{l}' text and a different '{r['lang']}' text to have come from")
            elif isinstance(by_lang.get(r["lang"]), dict) and by_lang[r["lang"]].get("lang") == l:
                out.append(f"{who}: '{l}' and '{r['lang']}' cannot each be written from the other")
    return out


def stale(entry: dict) -> list[str]:
    """'reason.nl (from en)' for each translation whose original has changed. The entry must have no `errors`."""
    return [f"{field}.{l} (from {r['lang']})" for field, by_lang in (entry.get("text_from") or {}).items()
            for l, r in by_lang.items() if fingerprint(texts(entry, field)[r["lang"]]) != r["hash"]]


def stamp(entry: dict, lang: str, source: str, restamp: bool = False) -> bool:
    """Record that the entry's `lang` texts were written from its `source` texts. An existing record is kept unless `restamp`."""
    changed = False
    for field in FIELDS:
        have = texts(entry, field)
        if lang not in have or source not in have or (not restamp and lang in (entry.get("text_from") or {}).get(field, {})):
            continue
        entry.setdefault("text_from", {}).setdefault(field, {})[lang] = {"lang": source, "hash": fingerprint(have[source])}
        other = entry["text_from"][field]
        if other.get(source, {}).get("lang") == lang:      # the direction has turned round
            del other[source]
        changed = True
    return changed


def main(argv: list[str]) -> int:
    import gemeenten
    import knowledge
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("stale")
    s = sub.add_parser("stamp")
    s.add_argument("gemeente")
    s.add_argument("lang", choices=localized.LANGUAGES)
    s.add_argument("--from", dest="source", required=True, choices=localized.LANGUAGES)
    s.add_argument("--street", action="append", default=[])
    args = ap.parse_args(argv)
    if args.cmd == "stale":
        n = 0
        for d in knowledge.shard_dirs():
            for e in knowledge.read_json(d / "corrections.json", {}).get("corrections", []):
                for what in [] if errors(e) else stale(e):
                    print(f"{d.name}: {e['street']}: {what}")
                    n += 1
        print(f"{n} stale translations")
        return 0
    path = knowledge.gemeente_dir(gemeenten.code_of(args.gemeente)) / "corrections.json"
    data = knowledge.read_json(path)
    n = sum(stamp(e, args.lang, args.source, restamp=bool(args.street)) for e in data["corrections"]
            if not args.street or e["street"] in args.street)
    knowledge.write_json(path, data)
    print(f"{n} entries recorded in {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
