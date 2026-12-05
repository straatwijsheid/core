"""Wikidata candidates for the labels of tier-2 answers (straatwijsheid#31): is there exactly one item this label can mean?

  python src/wikidata_labels.py person            fetch the person labels that have no list yet (resumable)
  python src/wikidata_labels.py place --status    how many are missing
  python src/wikidata_labels.py person --limit 20 only the first 20 (a trial)

`wikidata_candidates.py` looks up *street names* for the streets Wikidata matched. This looks up the *labels our own answers carry* (Queen Juliana,
Johannes Vermeer, Breda) for tier-2 answers, so the `wikidata_verified` rule can check that an item with that label or alias exists and is the only
one of its kind. The first 10 search results of each label go to build/enriched/wikidata_label_candidates.jsonl with what the rule needs (type,
occupations, sitelinks, labels and aliases). Requests go one at a time with a pause (about 4 s per name), and only the label is sent. The Wikidata
contact in config.local.toml or WIKIDATA_CONTACT is sent in the User-Agent, as for every other lookup."""
from __future__ import annotations

import json
import sys

import config
import reconcile
import wikidata_candidates as C
from tiers import evidence_tier

LABELS = config.ENRICHED / "wikidata_label_candidates.jsonl"
CHUNK = 25


def wanted(category: str) -> list[str]:
    rows = reconcile.compute_final()
    return sorted({r["entity_label"] for r in rows if r["category"] == category and r.get("entity_label") and r["source"] == "claude_knowledge" and evidence_tier(r) == 2})


def load() -> dict[str, list[dict]]:
    out = {}
    if LABELS.exists():
        for line in LABELS.open(encoding="utf-8"):
            o = json.loads(line)
            out[o["label"]] = o["hits"]
    return out


def search(label: str) -> tuple[str, list[dict]]:
    for language in ("nl", "en"):
        hits = C.get({"action": "wbsearchentities", "search": label, "language": language, "limit": 10, "type": "item"}).get("search", [])
        if hits:
            break
    return language, hits


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not args or args[0] not in ("person", "place"):
        sys.exit(__doc__)
    have = load()
    todo = [l for l in wanted(args[0]) if l not in have]
    if "--limit" in args:
        todo = todo[:int(args[args.index("--limit") + 1])]
    print(f"{len(todo)} {args[0]} labels without a candidate list", flush=True)
    if "--status" in args:
        return 0
    config.ensure_dirs()
    for start in range(0, len(todo), CHUNK):
        found = {label: search(label) for label in todo[start:start + CHUNK]}
        items = C.entities(sorted({h["id"] for _, hits in found.values() for h in hits}))
        with LABELS.open("a", encoding="utf-8") as f:
            for label, (language, hits) in found.items():
                rows = [dict(items[h["id"]], label=h.get("label"), description=h.get("description")) for h in hits]
                f.write(json.dumps({"label": label, "lang": language, "hits": rows}, ensure_ascii=False) + "\n")
        print(f"{min(start + CHUNK, len(todo))} / {len(todo)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
