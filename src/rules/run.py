"""Run the rule families against the dataset; each rule owns one override layer (src/overrides.py).

  python src/rules/run.py --list
  python src/rules/run.py --check [RULE ...]     dry run: what each rule proposes, relative to the layers below it
  python src/rules/run.py --apply RULE [...]     regenerate those rules' layers (knowledge/gemeenten/<province>/<gemeente>/overrides/<rule>.json) and nothing else
  python src/rules/run.py --review-corrections   compare every manual correction with what the rules alone say (straatwijsheid#96)
  python src/rules/run.py --apply --cascade RULE regenerate RULE and every enabled rule above it, in precedence order
                                                 (then `pipeline.py rebuild`, or reconcile / analyze / build_map / export_csv)
  python src/rules/run.py --apply RULE --accept-effects   also write layers that would make answers worse or different (read the list first)

With no rule named, every enabled rule runs (knowledge/global/rules_status.json lists the disabled ones). A rule computes its proposals from
the hand classifications plus the layers *below* it, never from its own previous layer, so re-applying is repeatable; the printed diff says
what a regeneration changed in its layer. Apply never replaces a tier-1 street (a verified identification) unless --force is given.

Every run also works out, in memory, how the final data would change (rules/effects.py). --apply writes nothing, for any of the named layers,
when a street's tier would get worse or its answer would change at the same tier, unless --accept-effects is given (straatwijsheid#83)."""
from __future__ import annotations

import argparse
import collections
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402
import gemeenten  # noqa: E402
import overrides  # noqa: E402

from rules import alias_match, audits, corrections, finer_type, stage_names, verified, directional, effects, hamlets, labels, osm, place_review, species, surnames, unconfirmed, vocabulary, osm_thing_link, town_hall, wrong_namesake    # noqa: E402
from rules.base import Context, Override                                               # noqa: E402
from tiers import evidence_tier                                                               # noqa: E402

STATUS = config.GLOBAL / "rules_status.json"
EXCLUSIONS = config.GLOBAL / "rule_exclusions.json"
STRONG = {1, 2}   # tiers that name a specific namesake
PRECEDENCE = overrides.PRECEDENCE   # later wins on the same street: reviewed corrections and external evidence last


def rule_directional(ctx):
    return [o for r in ctx.final if (o := directional.classify(r["gemeente_code"], r["street"], ctx.place_names))]


def rule_vocabulary(ctx):
    """Vocabulary matches for streets that do not already name a specific namesake."""
    return [o for r in ctx.final if evidence_tier(r) not in STRONG and (o := vocabulary.classify(r["gemeente_code"], r["street"]))]


def rule_titles(ctx):
    return [o for r in ctx.final if evidence_tier(r) == 5 and (o := vocabulary.classify_titles(r["gemeente_code"], r["street"]))]


def rule_species(ctx):
    out = []
    for r in ctx.final:
        if r["category"] != "thing" or not (r.get("subcategory") or "").startswith(("flora", "fauna")) or r["source"] != "claude_knowledge":
            continue
        d = r.get("entity_description") or None
        if d is not None and "Dutch name" in d:
            continue
        hit = species.describe(r["street"])
        if hit and (d in species.GENERIC_DESCRIPTIONS or d is None):
            en, la, stem = hit
            out.append(Override(r["gemeente_code"], r["street"], r["category"], r["subcategory"], en, species.description(la, stem), r["confidence"], notes=r.get("notes"), rule="species"))
    return out


def rule_name_resolver(ctx):
    from names import candidates as C, propose
    from osm_etymology import load as load_osm
    table = C.build_table(ctx, C.load_wikidata_records(), osm=load_osm())
    return [o for o, _ in propose.evaluate(ctx, table)]


def rule_corrections(ctx):
    from osm_etymology import load
    return corrections.apply(ctx, load())


def rule_osm(ctx):
    from osm_etymology import load
    return osm.propose(ctx, load())


def rule_osm_thing_link(ctx):
    from osm_etymology import load
    return osm_thing_link.propose(ctx, load())


def rule_osm_places(ctx):
    from rules import osm_places
    return osm_places.propose(ctx)


RULES = {
    "wikidata_alias_match": (alias_match.propose, "a person matched on the street name with a much less known namesake -> the well-known person who is also called that (tier 2)"),
    "wikidata_finer_type": (finer_type.propose, "a Wikidata-matched person gets the finer type the occupations and description say (the same function as the OSM path); tier stays 1"),
    "wikidata_verified": (verified.propose, "a tier-2 person or place answer whose label is exactly one human (or one place of our kind) on Wikidata -> the same answer verified (tier 1)"),
    "stage_name_match": (stage_names.propose, "one-word street name matched to a little-known person with the same one-word label (a stage name) -> a person, not identified"),
    "hamlet_names": (hamlets.propose, "street carrying a hamlet's name within 1 km (OSM) -> that hamlet, place / local name, tier 2; also over other readings"),
    "osm_thing_link": (rule_osm_thing_link, "a tier-2 thing whose street OpenStreetMap links to a Wikidata item -> the same answer verified (tier 1)"),
    "osm_places": (rule_osm_places, "street named like a hamlet/neighbourhood/stream/lake/park within 1 km (OSM) -> place / local name, tier 2"),
    "wrong_namesake": (wrong_namesake.propose, "automatic matches known to name the wrong person (Hemma for Queen Emma) -> the reviewed answer, or unidentified"),
    "name_resolver": (rule_name_resolver, "name-level resolver: kinds (and backed names) for streets at tiers 3-5, reviewed-safe changes only"),
    "corrections": (rule_corrections, "reviewed street-level corrections from knowledge/gemeenten/<province>/<gemeente>/corrections.json"),
    "label_cleanup": (labels.repair_saint_labels, "saint labels that repeat the road word (Saint Janstraat -> Saint John)"),
    "osm_etymology": (rule_osm, "OpenStreetMap name:etymology(:wikidata) -> the namesake, tier 1 (conflicts with our tier 1-2 are left alone)"),
    "directional_road": (rule_directional, "<Place>se<road> streets -> the place they lead to"),
    "vocabulary": (rule_vocabulary, "flowers, trees, birds, composers, painters, saints, science, myth, regions... by name"),
    "titles": (rule_titles, "Burgemeester/Pastoor/first-name patterns -> an unidentified person"),
    "town_hall": (town_hall.propose, "Raadhuis streets -> named for the town hall, tier 3 (also replaces the German label Rathaus)"),
    "species": (rule_species, "generic plant/animal description -> the actual species"),
    "bare_surname": (surnames.resolve, "Wikidata family-name-only matches, resolved with the buurt's naming theme"),
    "same_name_harmonise": (audits.harmonise_same_name, "same name, different class, no buurt support -> the majority class"),
    "person_consensus": (audits.person_consensus, "unidentified person streets take the kind of person the buurt supports"),
    "theme_forced_name_fit": (audits.theme_forced, "labels forced by a buurt theme need support from the name itself"),
    "wikidata_place_review": (place_review.review, "accepted Wikidata place matches that are not places, or have a misleading description"),
    "unconfirmed_match": (unconfirmed.propose, "automatic Wikidata matches that another match could replace and nothing supports -> same name, unconfirmed (tier 2)"),
}


def compare(ctx, proposals):
    same = diff = 0
    examples = []
    for o in proposals:
        cur = ctx.rows.get(o.key)
        if cur is None:
            continue
        if (cur["category"], cur.get("subcategory"), cur.get("entity_label")) == (o.category, o.subcategory, o.entity_label):
            same += 1
        else:
            diff += 1
            if len(examples) < 6:
                examples.append(f"{gemeenten.name_of(o.gemeente_code)[:10]:11}{o.street:28} now {cur['category']}/{cur.get('subcategory')}/{cur.get('entity_label')} -> {o.category}/{o.subcategory}/{o.entity_label}")
    return same, diff, examples


def review_corrections() -> int:
    """Each correction against what the layers below it (rules, OpenStreetMap, Wikidata) say on their own. Corrections go stale: the rules may
    later reach the same answer (the correction is redundant), a better tier, or a different answer at the same tier. Prints the ones to look at."""
    import reconcile
    below = {(r["gemeente_code"], r["street"]): r for r in reconcile.compute_final(upto="corrections")}
    ans = lambda o: (o.get("category"), o.get("subcategory"), o.get("entity_label"))
    groups = collections.defaultdict(list)
    for c in overrides.load_layer("corrections", disk=True):
        a = below.get((c["gemeente_code"], c["street"]))
        if a is None:
            groups["street no longer in the data"].append((c, None))
            continue
        tc, ta = evidence_tier(c), evidence_tier(a)
        if ans(a) == ans(c):
            groups["redundant: the rules reach the same answer"].append((c, a))
        elif a.get("source") == "wikidata":
            groups["overrides a Wikidata name match (usually why it exists)"].append((c, a))     # the match is by name; corrections exist to reject wrong ones
        elif a.get("source") == "osm_etymology":
            groups["an OpenStreetMap etymology tag now disagrees"].append((c, a))                 # independent evidence the correction may not have seen
        elif ta <= tc:
            groups["the rules disagree at the same or a better tier"].append((c, a))
        else:
            groups["the correction is still needed"].append((c, a))
    total = sum(len(v) for v in groups.values())
    print(f"{total} corrections compared with what the layers below them say:")
    for k in ("the correction is still needed", "overrides a Wikidata name match (usually why it exists)", "redundant: the rules reach the same answer", "an OpenStreetMap etymology tag now disagrees", "the rules disagree at the same or a better tier", "street no longer in the data"):
        print(f"  {len(groups.get(k, [])):5}  {k}")
    fmt = lambda o: f"{o['category']}/{o.get('subcategory')}/{o.get('entity_label')} (tier {evidence_tier(o)}, {o.get('source')})"
    for k in ("an OpenStreetMap etymology tag now disagrees", "the rules disagree at the same or a better tier", "redundant: the rules reach the same answer", "street no longer in the data"):
        if groups.get(k):
            print(f"\n{k} ({len(groups[k])}):")
            for c, a in groups[k][:40]:
                print(f"  {gemeenten.name_of(c['gemeente_code'])[:12]:13}{c['street'][:28]:29} correction {fmt(c)}" + (f"\n{'':43}rules      {fmt(a)}" if a else ""))
                if k != "redundant: the rules reach the same answer" and c.get("notes"):
                    print(f"{'':43}reason     {c['notes'][:110]}")
            if len(groups[k]) > 40:
                print(f"  ... and {len(groups[k]) - 40} more")
    return 0


def disabled() -> dict:
    return json.loads(STATUS.read_text()).get("disabled", {}) if STATUS.exists() else {}


TIER1_EXEMPT = ("wrong_namesake", "stage_name_match", "wikidata_alias_match", "wikidata_finer_type", "wikidata_place_review", "unconfirmed_match", "hamlet_names", "corrections", "osm_etymology")


def excluded_streets(n: str) -> dict:
    return json.loads(EXCLUSIONS.read_text()).get(n, {}) if EXCLUSIONS.exists() else {}


def progress_line(done: int, total: int, name: str, elapsed: float, now: float) -> str:
    """Where a run over several rules stands. The estimate assumes the rules left take as long as the average one so far."""
    head = f"... rule {done + 1}/{total} ({done * 100 // total}% done): {name}"
    if not done:
        return head
    per = elapsed / done
    left = per * (total - done)
    return f"{head}  {per:.0f} s per rule  ETA {time.strftime('%H:%M', time.localtime(now + left))} ({left / 60:.0f} min left)"


def layer_for(n: str, ctx, proposals, force: bool = False):
    """The layer a rule's proposals make: (records, entries added, accepted entries it would answer differently). Apply never replaces a tier-1
    street unless the rule is exempt or `force` is given; an append-only layer keeps every accepted entry as stored."""
    layer = {}
    for o in proposals:
        cur = ctx.rows.get(o.key)
        if cur is not None and not force and evidence_tier(cur) == 1 and n not in TIER1_EXEMPT:
            continue
        layer[o.key] = o.record()
    new = list(layer.values())
    added = differ = 0
    if n in overrides.APPEND_ONLY:
        new, added, differ = overrides.append_only(overrides.load_layer(n, disk=True), new)
    return new, added, differ


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--check", action="store_true", help="print what each rule proposes, relative to the layers below it")
    ap.add_argument("--apply", action="store_true", help="regenerate each named rule's override layer (and nothing else)")
    ap.add_argument("--review-corrections", action="store_true", help="compare every manual correction with what the rules alone say: redundant ones, better tiers, disagreements (read-only)")
    ap.add_argument("--verify", action="store_true", help="re-apply every enabled rule in memory, in order, and fail (exit 1) if any street's answer would change at the same tier or get a worse tier; writes nothing")
    ap.add_argument("--cascade", action="store_true", help="with --apply: also regenerate every enabled rule above the named ones, in order (layers above a rule were computed seeing its old output)")
    ap.add_argument("--force", action="store_true", help="allow replacing tier-1 (externally verified) streets")
    ap.add_argument("--accept-effects", action="store_true", help="with --apply: write even if streets would get a worse tier or a different answer at the same tier")
    ap.add_argument("rules", nargs="*")
    a = ap.parse_args(argv)
    verify = a.verify
    if a.review_corrections:
        return review_corrections()
    if verify and (a.apply or a.rules):
        sys.exit("--verify takes no rule names and does not combine with --apply: it re-applies every enabled rule in memory")
    a.apply = a.apply or verify
    import schema
    schema.require()                  # refuse an incompatible knowledge checkout before reading or writing any layer
    off = disabled()
    if a.list or not (a.check or a.apply):
        for k, (_, d) in RULES.items():
            print(f"{k:24} {'[disabled] ' if k in off else ''}{d}")
        return 0
    order = lambda names: sorted(names, key=lambda n: PRECEDENCE.index(n))
    unknown = [n for n in a.rules if n not in RULES]
    if unknown:
        sys.exit(f"unknown rule(s): {unknown}; see --list")
    names = order(a.rules or [n for n in RULES if n not in off])
    if a.cascade:
        first = PRECEDENCE.index(names[0])
        names = order(set(names) | {n for n in PRECEDENCE[first:] if n in RULES and n not in off})
    import reconcile
    pending = {}                       # --apply: the layers computed so far; they are written only when all of them pass the guard
    before = None                      # the final data as it stands now (with `pending` when applying)
    start = None                       # the final data on disk: the guard judges the net result against it
    began = time.time()
    for i, n in enumerate(names):
        print(progress_line(i, len(names), n, time.time() - began, time.time()), flush=True)     # flush: redirected output is buffered otherwise
        # what this rule sees: hand classifications and every rule layer *below* it, never its own layer or anything above
        # (a rule's proposals must not depend on its previous output, or regenerating would lose it)
        with overrides.pending(pending):
            ctx = Context.load(final=reconcile.compute_final(upto=n))
            proposals = RULES[n][0](ctx)
            if before is None:
                before = start = reconcile.compute_final()
        excluded = json.loads(EXCLUSIONS.read_text()).get(n, {}) if EXCLUSIONS.exists() else {}
        if excluded:
            dropped = [o for o in proposals if o.street in excluded]
            proposals = [o for o in proposals if o.street not in excluded]
            if dropped:
                print(f"\n[{n}] excluded {len(dropped)} reviewed-and-rejected: {sorted({o.street for o in dropped})}")
        same, diff, examples = compare(ctx, proposals)
        print(f"\n[{n}] proposes {len(proposals)}: {same} already in the data, {diff} would change")
        for e in examples:
            print("   ", e)
        new, added, differ = layer_for(n, ctx, proposals, a.force)
        if n in overrides.APPEND_ONLY:
            print(f"  accepted entries kept as they are: {len(new) - added}; proposals for streets without one: {added}; accepted entries this rule would answer differently today (kept): {differ}")
        change = overrides.diff(overrides.load_layer(n, disk=True), new)
        print(f"  layer {n}: {len(new)} entries; against the layer on disk: {change['added']} added, {change['removed']} removed, {change['changed']} changed, {change['unchanged']} unchanged")
        with overrides.pending({**pending, n: new}):
            after = reconcile.compute_final()
        effect = effects.compare(before, after)
        print(effect.line())
        if a.apply:
            pending[n] = new
            before = after             # the next layer is judged against the data as it will be after this one
    if verify:
        net = effects.compare(start, before)
        print(f"\nRe-applying every enabled rule in memory ({len(pending)} layers):\n{net.line()}")
        for kind, gemeente, street, was, now in net.examples:
            print(f"  {kind:8}{gemeente[:12]:13}{street:28} {was}  ->  {now}")
        if net.risky:
            print(f"\nVERIFY FAILED: a regeneration would change {net.changed} answers at the same tier and make {net.worse} worse. The layers no longer reproduce the data (straatwijsheid#83).")
            return 1
        print("verify ok: re-applying the rules makes no answer different or worse.")
        return 0
    if a.apply:
        net = effects.compare(start, before)
        if len(pending) > 1:
            print(f"\nNet effect of all {len(pending)} layers together:\n{net.line()}")
        if net.risky and not a.accept_effects:
            print(f"\nNOTHING WAS WRITTEN. Applying would make answers worse or different, not only better: {net.changed} changed, {net.worse} worse tier ({net.lost} lose their name).")
            for kind, gemeente, street, was, now in net.examples:
                print(f"  {kind:8}{gemeente[:12]:13}{street:28} {was}  ->  {now}")
            print("Read the list (a few streets of each kind are shown; `--check RULE` shows each layer's counts). If every change is intended, run the same command with --accept-effects.")
            return 1
        for n, new in pending.items():
            overrides.write_layer(n, new)
            print(f"  wrote {len(overrides.layer_files(n))} files {n}.json under {config.rel(config.KNOWLEDGE / 'gemeenten')}")
        print("\nnow re-run reconcile.py, analyze.py, build_map.py, export_csv.py (or `pipeline.py rebuild`)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
