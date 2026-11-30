"""Release measurements: a small fixed set of numbers about a build, and what changed since another one.

  python src/kpis.py                                   print the measurements and write build/output/KPIS.json.gz
  python src/kpis.py --compare previous-KPIS.json.gz   also print what changed since that file (a release asset)
  python src/kpis.py --examples 10                     with --compare: that many changed streets per kind of change
  python src/kpis.py --no-resolver                     skip the resolver test (it needs the name table; a few seconds)

Needs a build (`pipeline.py rebuild`); no network. Publish KPIS.json.gz with the release (docs/publishing.md): the next release
compares against it, so history lives in release assets, not in git.

What the numbers do and do not say. Tier shares measure how much evidence an answer has, not whether it is right: a rule that
labels more streets, wrongly, would improve them. The two agreement figures compare against OpenStreetMap etymology tags, which
others maintain, so they do test correctness; but tagged streets are mostly well-known names, and say little about obscure ones.
"""
from __future__ import annotations

import argparse
import collections
import gzip
import json
import random
import sys
from pathlib import Path

import config
import provenance
from osm_report import classify_pair, label_agrees

SCHEMA = 1
TIERS = ("1", "2", "3", "4", "5")
OSM_SOURCE = "osm_etymology"
FIELDS = ("tier", "category", "subcategory", "label", "source")     # per street, in this order


def key(row) -> str:
    return f"{row['gemeente_code']}|{row['street']}"


def tier_shares(rows) -> dict:
    """{'all' | way class: {'n': streets, '1'..'5': count}}"""
    out = {}
    for group, members in [("all", rows)] + [(w, [r for r in rows if r.get("way_class") == w]) for w in ("street", "path", "planned")]:
        c = collections.Counter(str(r["evidence_tier"]) for r in members)
        out[group] = {"n": len(members), **{t: c[t] for t in TIERS}}
    return out


def osm_agreement(by_key: dict, records: list) -> dict:
    """How our answers compare with OpenStreetMap's etymology tags. Agreement is measured only on streets whose answer did NOT
    come from those tags (otherwise the map would be marking its own work) and that we claim to have identified (tier 1-2)."""
    out = collections.Counter()
    for rec in records:
        row = by_key.get(key(rec))
        if row is None:
            out["tagged_not_in_our_streets"] += 1
            continue
        out["tagged"] += 1
        kind, detail = classify_pair(row, rec)
        if kind == "unusable":
            out["tag_kind_unusable"] += 1
            continue
        if row.get("source") == OSM_SOURCE:
            out["answer_taken_from_osm"] += 1
            if kind == "conflict":
                out["conflicts_with_osm_while_citing_it"] += 1
            continue
        if kind == "new":
            out["independent_not_identified"] += 1
            continue
        out["independent_compared"] += 1
        out["independent_category_agree"] += kind == "agree"
        theirs = " / ".join(i["label"] for i in rec["items"] if i.get("category") and i.get("label"))
        if row.get("entity_label") and theirs:
            out["independent_labels_compared"] += 1
            out["independent_label_agree"] += bool(label_agrees(row["entity_label"], theirs))
    return dict(out)


def resolver_test(records: list, n: int = 4000, seed: int = 7) -> dict:
    """The name resolver on OSM-tagged streets, with each street's own classification hidden and OpenStreetMap's kind as the truth.
    Run with and without Wikidata evidence: the second says how much rests on a name being known to Wikidata."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("names_run", Path(__file__).resolve().parent / "names" / "run.py")
    run = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(run)
    R, C = run.R, run.C
    ctx, table = run.load()
    cases = []
    for rec in records:
        row = ctx.rows.get((rec["gemeente_code"], rec["street"]))
        items = [i for i in rec["items"] if i.get("category")]
        if row is None or not items or len({i["category"] for i in items}) > 1:
            continue
        truth = R.norm_kind({"category": items[0]["category"], "subcategory": items[0]["subcategory"]})
        if truth is not None:
            cases.append((row, truth))
    cases = random.Random(seed).sample(cases, min(n, len(cases)))
    index = R.ContextIndex(ctx)
    scores = {"with_wikidata": (run.Score(), True), "without_wikidata": (run.Score(), False)}
    for row, truth in cases:
        index.remove(row)                                   # its own classification must not be part of its context
        buurt, wijk = index.counters(row)
        here = (row["gemeente_code"], row["street"])
        for score, use_wikidata in scores.values():
            result = R.resolve_street(table[C.name_key(row["street"])], buurt, wijk, street=here, exclude=here, mode="full",
                                      use_wikidata=use_wikidata)
            score.add(truth, None, result)
        index.add(row, C.TIER_WEIGHT[int(row["evidence_tier"])])
    return {name: {"n": s.n, "category_right": s.cat, "kind_right": s.kind, "accepted": s.accepted,
                   "accepted_category_right": s.acc_cat, "accepted_kind_right": s.acc_kind} for name, (s, _) in scores.items()}


def compute(rows: list, records: list, with_resolver: bool = True, prov: dict | None = None) -> dict:
    by_key = {key(r): r for r in rows}
    named = collections.Counter(r.get("source") or "" for r in rows if r.get("entity_label") and int(r["evidence_tier"]) <= 2)
    return {
        "schema": SCHEMA,
        "provenance": prov or {},
        "streets": len(rows),
        "gemeenten": len({r["gemeente_code"] for r in rows}),
        "tiers": tier_shares(rows),
        "named": {"identified_tier_1_2": sum(1 for r in rows if int(r["evidence_tier"]) <= 2), "with_a_namesake_tier_1_2": sum(named.values()),
                  "namesake_by_source": dict(sorted(named.items()))},
        "sources": dict(sorted(collections.Counter(r.get("source") or "" for r in rows).items())),
        "osm": osm_agreement(by_key, records),
        "resolver": resolver_test(records) if with_resolver else None,
        "by_street": {key(r): [int(r["evidence_tier"]), r.get("category"), r.get("subcategory"), r.get("entity_label"), r.get("source")] for r in rows},
    }


def compare(old: dict, new: dict) -> dict:
    """What changed between two measurement files, street by street. A change is filed under the new answer's source, which is
    usually (not always) what caused it. A finer type (subcategory) change is listed only when the category stayed the same; with a
    new category the finer type changes as a matter of course. {'added': [...], 'removed': [...], change kind: [(key, old, new)]}"""
    a, b = old["by_street"], new["by_street"]
    out = {"added": sorted(set(b) - set(a)), "removed": sorted(set(a) - set(b)), "tier_better": [], "tier_worse": [],
           "category_changed": [], "subcategory_changed": [], "namesake_gained": [], "namesake_lost": [], "namesake_replaced": []}
    for k in sorted(set(a) & set(b)):
        o, n = dict(zip(FIELDS, a[k])), dict(zip(FIELDS, b[k]))
        if n["tier"] != o["tier"]:
            out["tier_better" if n["tier"] < o["tier"] else "tier_worse"].append((k, o, n))
        if n["category"] != o["category"]:
            out["category_changed"].append((k, o, n))
        elif n["subcategory"] != o["subcategory"]:
            out["subcategory_changed"].append((k, o, n))
        if o["label"] != n["label"]:
            out["namesake_gained" if not o["label"] else "namesake_lost" if not n["label"] else "namesake_replaced"].append((k, o, n))
    return out


# ---- printing ----

def pct(a: int, b: int) -> str:
    return f"{a / b:.1%}" if b else "n/a"


def report(k: dict) -> str:
    L = [f"{k['streets']:,} streets in {k['gemeenten']} gemeenten", "", "Evidence tiers (share of streets)",
         f"  {'':8}{'streets':>9}" + "".join(f"{'tier ' + t:>9}" for t in TIERS)]
    for group, v in k["tiers"].items():
        L.append(f"  {group:8}{v['n']:>9,}" + "".join(f"{pct(v[t], v['n']):>9}" for t in TIERS))
    L += ["", f"Identified with a named namesake (tier 1-2): {pct(k['named']['with_a_namesake_tier_1_2'], k['streets'])}"]
    o = k["osm"]
    g = lambda name: o.get(name, 0)
    L += ["", f"OpenStreetMap etymology tags: {g('tagged'):,} of our streets ({g('answer_taken_from_osm'):,} take their answer from the tag; not counted below)",
          f"  independent answers, category agrees: {pct(g('independent_category_agree'), g('independent_compared'))} "
          f"of {g('independent_compared'):,}",
          f"  independent answers, namesake agrees: {pct(g('independent_label_agree'), g('independent_labels_compared'))} "
          f"of {g('independent_labels_compared'):,}"]
    if k.get("resolver"):
        L += ["", "Name resolver on tagged streets (own answer hidden, OpenStreetMap's kind as truth)"]
        for name, s in k["resolver"].items():
            L.append(f"  {name.replace('_', ' '):17} answers {pct(s['accepted'], s['n']):>6} of {s['n']:,}; when it answers: category right "
                     f"{pct(s['accepted_category_right'], s['accepted'])}, kind right {pct(s['accepted_kind_right'], s['accepted'])}")
    p = k.get("provenance") or {}
    if p:
        L += ["", f"Inputs: code {p.get('code', {}).get('commit')}{' (modified)' if p.get('code', {}).get('dirty') else ''}, knowledge "
                  f"{p.get('knowledge', {}).get('commit')}{' (modified)' if p.get('knowledge', {}).get('dirty') else ''}"]
    return "\n".join(L)


def report_changes(old: dict, new: dict, changes: dict, examples: int = 0) -> str:
    commit = (old.get("provenance") or {}).get("code", {}).get("commit") or "unknown code"
    L = [f"Changed since the build from {commit}", "",
         f"  {'measure':44}{'before':>9}{'now':>9}"]

    def line(label, f):
        try:
            L.append(f"  {label:44}{f(old):>9}{f(new):>9}")
        except (KeyError, TypeError):
            pass
    line("streets", lambda k: f"{k['streets']:,}")
    for t in TIERS:
        line(f"tier {t}", lambda k: pct(k["tiers"]["all"][t], k["tiers"]["all"]["n"]))
    line("with a named namesake (tier 1-2)", lambda k: pct(k["named"]["with_a_namesake_tier_1_2"], k["streets"]))
    line("OSM: independent category agreement", lambda k: pct(k["osm"].get("independent_category_agree", 0), k["osm"].get("independent_compared", 0)))
    line("OSM: independent namesake agreement", lambda k: pct(k["osm"].get("independent_label_agree", 0), k["osm"].get("independent_labels_compared", 0)))
    line("resolver: right when it answers (category)", lambda k: pct(k["resolver"]["with_wikidata"]["accepted_category_right"], k["resolver"]["with_wikidata"]["accepted"]))
    L += ["", f"  streets added {len(changes['added']):,}, removed {len(changes['removed']):,}"]
    for kind in ("tier_better", "tier_worse", "category_changed", "subcategory_changed", "namesake_gained", "namesake_lost", "namesake_replaced"):
        items = changes[kind]
        by_source = collections.Counter(n["source"] for _, _, n in items)
        L.append(f"  {kind.replace('_', ' '):20}{len(items):>7,}" + (("   by new source: " + ", ".join(f"{s} {c:,}" for s, c in by_source.most_common(5))) if items else ""))
        finer = kind == "subcategory_changed"
        if finer and items:                                   # which finer types moved where says more than the source does
            moves = collections.Counter(f"{o['subcategory'] or 'none'} -> {n['subcategory'] or 'none'}" for _, o, n in items)
            L.append("      most common: " + ", ".join(f"{m} {c:,}" for m, c in moves.most_common(5)))
        for k, o, n in random.Random(1).sample(items, min(examples, len(items))):
            was, now = (f"{v['category']}" + (f".{v['subcategory'] or 'none'}" if finer else "") + f"/{v['label']}" for v in (o, n))
            L.append(f"      {k:44} {o['tier']} {was}  ->  {n['tier']} {now}  [{n['source']}]")
    return "\n".join(L)


# ---- files ----

def read(path) -> dict:
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as f:
        k = json.load(f)
    if k.get("schema") != SCHEMA:
        sys.exit(f"{path}: measurement file schema {k.get('schema')}, this script reads {SCHEMA}")
    return k


def write(k: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(json.dumps(k, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9, mtime=0))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compare", metavar="FILE")
    ap.add_argument("--examples", type=int, default=0)
    ap.add_argument("--no-resolver", action="store_true")
    ap.add_argument("--out", default=str(config.OUTPUT / "KPIS.json.gz"))
    a = ap.parse_args(argv)
    old = read(a.compare) if a.compare else None          # read first: --out may be the same file
    rows = json.loads((config.ENRICHED / "streets_final.json").read_text())
    records = json.loads((config.ENRICHED / "osm_etymology.json").read_text())
    k = compute(rows, records, with_resolver=not a.no_resolver, prov=provenance.collect())
    print(report(k))
    if old:
        print("\n" + report_changes(old, k, compare(old, k), a.examples))
    write(k, Path(a.out))
    print(f"\nwrote {a.out}")


if __name__ == "__main__":
    main()
