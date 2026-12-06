"""After an OpenStreetMap refresh: what would the new snapshots change in our answers, and apply it (straatwijsheid#36).

  python src/osm_apply.py              the report only: nothing is written
  python src/osm_apply.py --apply      also write the osm_etymology and osm_places layers, run `rules/run.py --verify`, and rebuild the map data

Run it after `osm_refresh.py` (the monthly scheduled task does that). It writes build/output/OSM_APPLY.md and prints it:

  new answers          streets OpenStreetMap now tags that we had no answer from OSM for (added to the append-only osm_etymology layer)
  answers that differ  stored osm_etymology entries the rule would answer differently today (kept as stored: the layer is append-only; a
                       change in the finer type, or an OSM edit, is for a person to accept)
  lost their OSM tag   stored osm_etymology entries whose street has no OSM etymology record any more: their tier-1 evidence is gone
  tier changes         streets whose evidence tier would improve or get worse once both layers are applied (names listed)

`--apply` writes the layers into the knowledge checkout and leaves the commit, branch and pull request to the person running it. It refuses, as
`rules/run.py --apply` does, when the net effect makes answers worse or different (nothing is written then)."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import config
import overrides
import reconcile
from rules import effects, run
from rules.base import Context

RULES = ("osm_etymology", "osm_places")          # in precedence order
SHOWN = 25
REPORT = config.OUTPUT / "OSM_APPLY.md"


def _value(o: dict) -> tuple:
    return tuple(o.get(f) for f in ("category", "subcategory", "entity_label"))


def differing(stored: list[dict], proposed: list) -> list[tuple]:
    """(street, stored answer, proposed answer) for stored entries the rule would answer differently today."""
    have = {(o["gemeente_code"], o["street"]): o for o in stored}
    out = []
    for p in proposed:
        o = have.get((p.gemeente_code, p.street))
        if o is not None and _value(o) != (p.category, p.subcategory, p.entity_label):
            out.append((p.street, _value(o), (p.category, p.subcategory, p.entity_label)))
    return out


def lost(stored: list[dict], records: list[dict]) -> list[dict]:
    """Stored osm_etymology entries whose street has no OSM etymology record in the current snapshot."""
    tagged = {(r["gemeente_code"], r["street"]) for r in records}
    return [o for o in stored if (o["gemeente_code"], o["street"]) not in tagged]


def new_entries(stored: list[dict], proposed: list) -> list:
    have = {(o["gemeente_code"], o["street"]) for o in stored}
    return [p for p in proposed if (p.gemeente_code, p.street) not in have]


def plan() -> dict:
    """Compute, without writing anything, what the current snapshots would do."""
    from osm_etymology import load
    records = load()
    before = start = reconcile.compute_final()
    pending, out = {}, {}
    for n in RULES:
        with overrides.pending(pending):
            ctx = Context.load(final=reconcile.compute_final(upto=n))
            proposals = run.RULES[n][0](ctx)
        excluded = run.excluded_streets(n)
        proposals = [o for o in proposals if o.street not in excluded]
        new, added, differ = run.layer_for(n, ctx, proposals)
        stored = overrides.load_layer(n, disk=True)
        pending[n] = new
        out[n] = {"proposals": proposals, "stored": stored, "layer": new, "added": added}
        if n == "osm_etymology":
            out[n]["new"] = new_entries(stored, proposals)
            out[n]["differ"] = differing(stored, proposals)
            out[n]["lost"] = lost(stored, records)
    with overrides.pending(pending):
        after = reconcile.compute_final()
    out["effect"] = effects.compare(start, after)
    out["start"], out["after"] = start, after
    out["pending"] = pending
    return out


def text(p: dict) -> str:
    import json
    meta = config.OSM_EXTRACT_DIR / "META.json"
    stamp = json.loads(meta.read_text()).get("data_timestamp") if meta.exists() else None
    e = p["osm_etymology"]
    lines = [f"# OSM apply report", "", f"Snapshots from the extract of {stamp or 'unknown date'} ({config.OSM_SOURCE}). Nothing is written without `--apply`.", ""]
    lines += [f"## osm_etymology: {len(e['stored'])} stored entries, {len(e['proposals'])} proposals", ""]
    lines += [f"**New answers: {len(e['new'])}**"] + [f"- {o.street}: {o.category}/{o.subcategory}/{o.entity_label} ({o.notes})" for o in e["new"][:SHOWN]] + [""]
    lines += [f"**Stored answers the rule would give differently today, kept as stored: {len(e['differ'])}**"]
    lines += [f"- {s}: {a[0]}/{a[1]}/{a[2]}  ->  {b[0]}/{b[1]}/{b[2]}" for s, a, b in e["differ"][:SHOWN]] + [""]
    lines += [f"**Stored entries whose street has no OSM etymology record any more: {len(e['lost'])}** (their tier-1 evidence is gone)"]
    lines += [f"- {o['gemeente']} {o['street']}: {o.get('entity_label')}" for o in e["lost"][:SHOWN]] + [""]
    pl = p["osm_places"]
    lines += [f"## osm_places: {len(pl['stored'])} stored entries, {len(pl['layer'])} in the regenerated layer", ""]
    eff = p["effect"]
    lines += ["## Effect on the map", "", eff.line().strip(), ""]
    lines += [f"- {k}: {g} {s}: {a} -> {b}" for k, g, s, a, b in eff.examples]
    # which streets improve: the examples above show only worse/changed ones; list a few improvements too
    old = {(r["gemeente_code"], r["street"]): r for r in p["start"]}
    better = [(r, old[(r["gemeente_code"], r["street"])]) for r in p["after"] if (r["gemeente_code"], r["street"]) in old
              and r["evidence_tier"] < old[(r["gemeente_code"], r["street"])]["evidence_tier"]]
    lines += ["", f"**Better tier: {len(better)}**"] + [f"- {r['gemeente']} {r['street']}: tier {o['evidence_tier']} -> {r['evidence_tier']} ({r.get('entity_label')})" for r, o in better[:SHOWN]]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="write the layers, verify, rebuild")
    a = ap.parse_args(argv)
    p = plan()
    report = text(p)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(report)
    print(report)
    print(f"-> {config.rel(REPORT)}")
    if not a.apply:
        return 0
    if p["effect"].risky:
        print("NOTHING WAS WRITTEN: applying would make answers worse or different, not only better. Read the effect above.")
        return 1
    for n in RULES:
        overrides.write_layer(n, p["pending"][n])
        print(f"wrote {len(overrides.layer_files(n))} files {n}.json under {config.rel(config.KNOWLEDGE / 'gemeenten')}")
    src = Path(__file__).resolve().parent
    py = sys.executable
    if subprocess.run([py, str(src / "rules" / "run.py"), "--verify"]).returncode:
        print("VERIFY FAILED: the layers no longer reproduce the data (see above); not rebuilding.")
        return 1
    subprocess.run([py, str(src / "pipeline.py"), "rebuild"], check=True)
    print("\nRebuilt. Review the knowledge changes (git -C knowledge status), then branch, commit and open the pull requests.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
