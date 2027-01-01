"""Fetches Wikidata's Dutch description for namesakes whose description the map shows in English only, into the knowledge repository's
global/description_translations.json (dutch.py puts them on the map). Wikidata descriptions are CC0.

  python src/wikidata_dutch.py            fetch what is missing, for the streets of the last build
  python src/wikidata_dutch.py --dry-run  only count what would be fetched

A Dutch description is taken only from an item whose current English (or Dutch) description is exactly the one on the map, so that it
describes the same thing. Several matching items that disagree give nothing. Entries already in the file are left alone."""
from __future__ import annotations

import argparse
import collections
import json
import re
import time

import requests

import config
import dutch
import knowledge
from map_style import TRUSTED_ENTITY_SOURCES

API = "https://www.wikidata.org/w/api.php"
CANDIDATES = ("wikidata_candidates.jsonl", "wikidata_label_candidates.jsonl")
AGENT = "street-name-descriptions/1.0" + (f" ({config.CONTACT})" if config.CONTACT else "")


def wanted(streets: list[dict], found: dict) -> dict:
    """{(namesake, English description): source QID or None} for the descriptions that have no Dutch yet."""
    out = {}
    for s in streets:
        entity, english = s.get("entity_label"), s.get("entity_description")
        if not entity or not english or s.get("source") not in TRUSTED_ENTITY_SOURCES or s.get("entity_description_nl"):
            continue
        if dutch.description(english, entity, entity, found):
            continue
        m = re.search(r"wikidata\.org/wiki/(Q\d+)", s.get("source_url") or "")
        out[(entity, english)] = out.get((entity, english)) or (m and m.group(1))
    return out


def cached_items() -> dict:
    """{(label, English description): {QIDs}} from the lookups the build has already made."""
    out = collections.defaultdict(set)
    for name in CANDIDATES:
        path = config.ENRICHED / name
        for line in path.read_text().splitlines() if path.exists() else []:
            for hit in json.loads(line).get("hits", []):
                out[(hit.get("label"), hit.get("description"))].add(hit["qid"])
    path = config.ENRICHED / "all_streets_wikidata.jsonl"
    for line in path.read_text().splitlines() if path.exists() else []:
        row = json.loads(line)
        if row.get("wikidata_qid"):
            out[(row.get("wikidata_label"), row.get("wikidata_description"))].add(row["wikidata_qid"])
    return out


def useful(nl: str) -> bool:
    """False for a Dutch description that says less than the English: a list page, or a single capitalised word (mostly a county or country)."""
    return not nl.startswith("Wikimedia-") and not re.fullmatch(r"[A-ZÀ-Þ][\wÀ-ÿ'-]+", nl)


def choose(english: str, items: list[dict]) -> tuple[str, str] | None:
    """(Dutch description, QID) from the items' descriptions ({"id", "en", "nl"}), or None."""
    same = [i for i in items if english in (i.get("en"), i.get("nl")) and i.get("nl") and useful(i["nl"])]
    if len({i["nl"] for i in same}) != 1:
        return None
    return same[0]["nl"], min((i["id"] for i in same), key=lambda q: int(q[1:]))


def fetch(qids: list[str], session) -> dict:
    """{QID: {"id", "en", "nl"}}"""
    out = {}
    for i in range(0, len(qids), 50):
        for attempt in range(6):
            r = session.get(API, params={"action": "wbgetentities", "ids": "|".join(qids[i:i + 50]), "props": "descriptions",
                                         "languages": "nl|en", "format": "json", "maxlag": 5}, timeout=30)
            if r.status_code == 200 and "entities" in r.json():
                break
            time.sleep(int(r.headers.get("Retry-After", 5 * (attempt + 1))))
        else:
            raise RuntimeError(f"Wikidata did not answer: HTTP {r.status_code} {r.text[:200]}")
        for asked, e in r.json()["entities"].items():
            key = e.get("redirects", {}).get("from", asked)
            out[key] = {"id": e.get("id", key), **{l: v["value"] for l, v in e.get("descriptions", {}).items()}}
        if i // 50 % 20 == 0:
            print(f"{min(i + 50, len(qids))}/{len(qids)} items", flush=True)
        time.sleep(0.2)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    found = dutch.fetched()
    need = wanted(json.loads((config.ENRICHED / "streets_final.json").read_text()), found)
    cached = cached_items()
    items = {k: ({q} if q else set()) | cached.get(k, set()) for k, q in need.items()}
    qids = sorted({q for v in items.values() for q in v}, key=lambda q: int(q[1:]))
    print(f"{len(need)} descriptions without Dutch, {sum(bool(v) for v in items.values())} with a Wikidata item, {len(qids)} items")
    if args.dry_run:
        return
    session = requests.Session()
    session.headers["User-Agent"] = AGENT
    described = fetch(qids, session)
    added = 0
    for (entity, english), ids in items.items():
        pick = choose(english, [described[q] for q in sorted(ids) if q in described])
        if pick:
            found.setdefault(entity, {})[english] = {"nl": pick[0], "wikidata": pick[1]}
            added += 1
    path = knowledge.global_dir() / "description_translations.json"
    path.write_text(json.dumps(found, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    print(f"added {added} descriptions")


if __name__ == "__main__":
    main()
