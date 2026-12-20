"""Candidate lists for the `unconfirmed_match` rule: for every verified Wikidata street, all the items its name could mean.

  python src/wikidata_candidates.py            fetch the names that have no list yet (resumable)
  python src/wikidata_candidates.py --status   how many are missing

The lookup (enrich_wikidata.py) keeps only the item it picked. This keeps the first 20 search results of each name, with what the rule needs
to compare them, in build/enriched/wikidata_candidates.jsonl. Requests go one at a time with a pause, because Wikidata throttles: count on
about 7 seconds per name. Only names are sent."""
from __future__ import annotations

import json
import re
import sys
import time

import config
import enrich_wikidata as W
# rules.unconfirmed (and with it the analysis code) is imported where needed, so a Raspberry Pi that only fetches does not need geopandas (remote_lookup.py)

GAP, CHUNK = 4.0, 25


def get(params: dict) -> dict:
    for _ in range(30):
        time.sleep(GAP)
        r = W._session.get(W.WD_API, params=dict(params, format="json"), timeout=60)
        if r.status_code in (429, 502, 503, 504):
            time.sleep(int(r.headers.get("retry-after", 60)) + 2)
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError("Wikidata is still throttling; run again later (what was fetched is kept)")


def search(name: str) -> tuple[str, list[dict]]:
    for language in ("nl", "en"):
        hits = get({"action": "wbsearchentities", "search": name, "language": language, "limit": 20, "type": "item"}).get("search", [])
        if hits:
            break
    return language, hits


def born_year(entity: dict) -> int | None:
    for c in entity.get("claims", {}).get("P569", []):
        try:
            return int(re.match(r"([+-]\d+)-", c["mainsnak"]["datavalue"]["value"]["time"]).group(1))
        except (KeyError, TypeError, AttributeError):
            pass
    return None


def slim(qid: str, entity: dict) -> dict:
    ids = lambda prop: W._claim_qids(entity, prop)
    names = {v["value"] for v in entity.get("labels", {}).values()} | {a["value"] for al in entity.get("aliases", {}).values() for a in al}
    return {"p31": ids("P31"), "occ": ids("P106"), "cit": ids("P27"), "born": born_year(entity), "sitelinks": len(entity.get("sitelinks", {})),
            "nlwiki": "nlwiki" in entity.get("sitelinks", {}), "names": sorted(names), "qid": qid}


def entities(qids: list[str]) -> dict[str, dict]:
    out = {}
    for i in range(0, len(qids), 50):
        batch = qids[i:i + 50]
        got = get({"action": "wbgetentities", "ids": "|".join(batch), "props": "claims|labels|descriptions|aliases|sitelinks",
                   "languages": "nl|en|mul"}).get("entities", {})
        out.update({q: slim(q, got.get(q, {})) for q in batch})
    return out


def missing() -> list[str]:
    import reconcile
    from rules import unconfirmed
    rows = reconcile.compute_final(exclude=unconfirmed.NOT_JUDGED)
    have = unconfirmed.load_candidates() if unconfirmed.CANDIDATES.exists() else {}
    return sorted({W.core_name(r["street"]) for r in unconfirmed.verified(rows)} - set(have))


def fetch_rows(names: list[str]) -> list[dict]:
    """The candidate-list rows (one per name, the format of wikidata_candidates.jsonl) for these names."""
    found = {name: search(name) for name in names}
    items = entities(sorted({h["id"] for _, hits in found.values() for h in hits}))
    return [{"core": name, "lang": language,
             "hits": [dict(items[h["id"]], label=h.get("label"), description=h.get("description"), match=(h.get("match") or {}).get("text")) for h in hits]}
            for name, (language, hits) in found.items()]


def main(argv=None) -> int:
    from rules import unconfirmed
    args = sys.argv[1:] if argv is None else argv
    todo = missing()
    print(f"{len(todo)} names without a candidate list", flush=True)
    if "--status" in args:
        return 0
    config.ensure_dirs()
    for start in range(0, len(todo), CHUNK):
        rows = fetch_rows(todo[start:start + CHUNK])
        with unconfirmed.CANDIDATES.open("a") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{min(start + CHUNK, len(todo))} / {len(todo)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
