"""A fixed, hand-checked sample of streets: the only measurement of whether the map's answers are right.

  python src/audit.py draw               draw the sample from the current build and write the sheets (once; refuses to overwrite)
  python src/audit.py score              accuracy from the filled-in sheets, and what the current build changed since they were drawn
  python src/audit.py score --list       also list the streets whose answer changed since the sample was drawn

The sample lives in the knowledge repository, audit/: sample.json (frozen: which streets, and what the map said about each when it
was drawn), SHEET.md and SHEET-eindhoven.md (where the verdicts are typed). Only streets about which the map claims something
(tiers 1 to 4) are sampled. The sheets do not show the evidence tier or the source, so a verdict is not swayed by them.

The main sample is stratified: the groups most likely to be wrong are sampled more heavily than their share of streets, and the
overall figure weighs each group back to its true share. The Eindhoven set is a separate extra for a checker who knows the city;
it is never mixed into the overall figure."""
from __future__ import annotations

import argparse
import collections
import json
import math
import random
import re
import sys
from pathlib import Path

import config
import provenance
from tiers import THEME_SOURCES

SEED = 20261129
AUDIT = config.KNOWLEDGE / "audit"
EINDHOVEN = "GM0772"
GENERAL = "manually researched"            # the note on namesakes that rest on general knowledge alone

# (id, what it is, streets to sample)
STRATA = [
    ("external", "identified with external evidence (tier 1)", 25),
    ("general", "namesake from general knowledge, no source (tier 2)", 60),
    ("derived", "namesake from a rule or the OpenStreetMap places list (tier 2)", 35),
    ("kind_name", "kind only, from the name (tier 3)", 30),
    ("theme", "kind from the neighbourhood's naming theme (tier 4)", 35),
    ("kind_other", "other weak readings (tier 4)", 15),
]
EXTRA_EINDHOVEN = 50

VERDICTS = {"y": "right", "yes": "right", "right": "right", "p": "partly", "partly": "partly", "n": "wrong", "no": "wrong",
            "wrong": "wrong", "?": "unsure", "unsure": "unsure"}
KINDS = {"person": "a person", "place": "a place", "thing": "a thing or concept"}


def stratum(row) -> str | None:
    tier = int(row["evidence_tier"])
    if row.get("category") not in KINDS or tier > 4:
        return None
    if tier == 1:
        return "external"
    if tier == 2:
        return "general" if row.get("source") == "claude_knowledge" and (row.get("notes") or "").startswith(GENERAL) else "derived"
    if tier == 3:
        return "kind_name"
    return "theme" if row.get("source") in THEME_SOURCES else "kind_other"


def key(row) -> str:
    return f"{row['gemeente_code']}|{row['street']}"


def text(value) -> str | None:
    """A text field of the build, or None: a missing value can arrive as NaN (a float)."""
    return value if isinstance(value, str) and value else None


def claim_of(row) -> dict:
    return {"category": row.get("category"), "subcategory": text(row.get("subcategory")), "label": text(row.get("entity_label"))}


def pick(rows: list, n: int, rng: random.Random) -> list:
    rows = sorted(rows, key=key)
    return rng.sample(rows, min(n, len(rows)))


def draw_sample(rows: list, seed: int = SEED) -> dict:
    rng = random.Random(seed)
    groups = collections.defaultdict(list)
    for r in rows:
        s = stratum(r)
        if s:
            groups[s].append(r)
    chosen = [(name, r) for name, _, n in STRATA for r in pick(groups[name], n, rng)]

    def item(ident, group, r):
        return {"id": ident, "stratum": group, "key": key(r), "gemeente": r["gemeente"], "gemeente_code": r["gemeente_code"],
                "street": r["street"], "buurt": text(r.get("buurt")), "claim": claim_of(r), "description": text(r.get("entity_description"))}

    # ids are given in reading order, so that they say nothing about the group
    chosen.sort(key=lambda x: (x[1]["gemeente"], x[1]["street"]))
    main = [item(f"{i:03d}", group, r) for i, (group, r) in enumerate(chosen, 1)]
    taken = {it["key"] for it in main}
    local = [r for r in rows if r["gemeente_code"] == EINDHOVEN and stratum(r) and key(r) not in taken]
    extra = sorted(pick(local, EXTRA_EINDHOVEN, rng), key=lambda r: (text(r.get("buurt")) or "", r["street"]))
    return {"seed": seed, "population": {name: len(groups[name]) for name, _, _ in STRATA},
            "main": main, "eindhoven": [item(f"E{i:02d}", stratum(r), r) for i, r in enumerate(extra, 1)]}


# ---- the sheets ----

def cell(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").replace("|", "/")).strip()


def says(it: dict) -> str:
    c = it["claim"]
    kind = KINDS[c["category"]]
    sub = (c.get("subcategory") or "").replace("_", " ")
    detail = f" ({sub})" if sub and sub not in ("other", "unspecified individual") else ""
    if not c.get("label"):
        return cell(f"{kind}{detail}; no namesake named")
    text = f"**{c['label']}**" + (f": {it['description']}" if it.get("description") else "")
    return cell(f"{text} · {kind}{detail}")


HOW_TO = """For each street, type one letter in **Verdict**:

| Verdict | Meaning |
|---|---|
| `Y` | right: what the map says is correct (for "no namesake named", the kind is correct) |
| `P` | partly: person / place / thing is right, but the namesake or the finer kind in brackets is wrong |
| `N` | wrong: it is not even the right one of person / place / thing, or there is no such namesake behind the name |
| `?` | cannot tell |

In **Notes**, for `P` or `N`, say what it should be if you know, **starting with `person`, `place` or `thing`** (for example
`thing: a kind of apple`), and how you know. `?` is a perfectly good answer: do not force one. Leave rows you have not looked at
empty. A short sitting at a time is fine. Do not use the `|` character in a note, and do not edit the other columns.
"""


def sheet(title: str, intro: str, items: list, group_by) -> str:
    out = [f"# {title}", "", intro, "", HOW_TO]
    last = None
    for it in items:
        group = group_by(it)
        if group != last:
            code = it["gemeente_code"].lower()
            out += ["", f"## {group}", "", f"[Open on the map](https://maps.straatwijsheid.nl/?g={code}) (search for the street there)", "",
                    "| # | Street | Buurt | The map says | Verdict | Notes |", "|---|---|---|---|---|---|"]
            last = group
        out.append(f"| {it['id']} | {cell(it['street'])} | {cell(it.get('buurt'))} | {says(it)} |  |  |")
    return "\n".join(out) + "\n"


def parse_sheet(text: str) -> dict:
    """{id: (verdict or None, note)}; raises ValueError on a verdict it does not know."""
    out = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 6 or not re.fullmatch(r"\d{3}|E\d{2}", cells[0]):
            continue
        raw, note = cells[4].strip("`*. ").lower(), "|".join(cells[5:]).strip()
        if raw and raw not in VERDICTS:
            raise ValueError(f"row {cells[0]}: unknown verdict '{cells[4]}' (use Y, P, N or ?)")
        out[cells[0]] = (VERDICTS.get(raw), note)
    return out


# ---- scoring ----

def wilson(good: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p = good / n
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (mid - half) / (1 + z * z / n)), min(1.0, (mid + half) / (1 + z * z / n))


def accuracy(items: list, verdicts: dict) -> dict:
    """Per stratum: judged (Y, P or N), right, kind_right (Y or P), unsure."""
    out = collections.defaultdict(collections.Counter)
    for it in items:
        v = verdicts.get(it["id"], (None, ""))[0]
        c = out[it["stratum"]]
        c["sampled"] += 1
        if v == "unsure":
            c["unsure"] += 1
        elif v:
            c["judged"] += 1
            c["right"] += v == "right"
            c["kind_right"] += v in ("right", "partly")
    return out


def weighted(per: dict, population: dict, what: str) -> tuple[float, float, float] | None:
    """(estimate, low, high) over the groups, each weighted by its true share of streets. None until every group has a judgement."""
    if any(per[g]["judged"] == 0 for g in population if population[g]):
        return None
    total = sum(population.values())
    estimate = variance = 0.0
    for g, size in population.items():
        if not size:
            continue
        w, n, good = size / total, per[g]["judged"], per[g][what]
        p = good / n
        smoothed = (good + 1) / (n + 2)                    # so that a group with all right or all wrong still counts as uncertain
        estimate += w * p
        variance += w * w * smoothed * (1 - smoothed) / n
    half = 1.96 * math.sqrt(variance)
    return estimate, max(0.0, estimate - half), min(1.0, estimate + half)


def stated_kind(note: str) -> str | None:
    m = re.match(r"\s*(person|place|thing)\b", note or "", re.I)
    return m.group(1).lower() if m else None


def changes(items: list, verdicts: dict, current: dict) -> dict:
    """What the current build did to judged streets whose answer is no longer the one judged.
    {'broke': was right, now says something else; 'kind_fixed' / 'kind_still_wrong': judged P or N with the right kind in the note;
     'rejudge': judged P or N, new answer, cannot be scored automatically; 'gone': the street is no longer there}"""
    out = collections.defaultdict(list)
    for it in items:
        v, note = verdicts.get(it["id"], (None, ""))
        if v in (None, "unsure"):
            continue
        row = current.get(it["key"])
        if row is None:
            out["gone"].append((it, None))
            continue
        now = claim_of(row)
        if now == it["claim"]:
            continue
        if v == "right":
            out["broke"].append((it, now))
            continue
        truth = stated_kind(note)
        if v == "wrong" and truth:
            out["kind_fixed" if now["category"] == truth else "kind_still_wrong"].append((it, now))
        else:
            out["rejudge"].append((it, now))
    return out


def pct(a, b) -> str:
    return f"{a / b:.0%}" if b else "-"


def score_report(sample: dict, verdicts: dict, current: dict, listing: bool = False) -> str:
    per = accuracy(sample["main"], verdicts)
    L = ["Accuracy of the answers as they were when the sample was drawn (judged = Y, P or N)", "",
         f"  {'group':64}{'judged':>7}{'unsure':>7}{'right':>7}{'95% range':>12}{'kind right':>12}"]
    for name, text, _ in STRATA:
        c = per[name]
        low, high = wilson(c["right"], c["judged"])
        span = f"{low:.0%}-{high:.0%}" if c["judged"] else "-"
        L.append(f"  {text:64}{c['judged']:>7}{c['unsure']:>7}{pct(c['right'], c['judged']):>7}{span:>12}{pct(c['kind_right'], c['judged']):>12}")
    judged, unsure = sum(c["judged"] for c in per.values()), sum(c["unsure"] for c in per.values())
    L += ["", f"  {judged} judged, {unsure} unsure, {len(sample['main']) - judged - unsure} not looked at yet"]
    for what, label in (("right", "right"), ("kind_right", "kind right (person / place / thing)")):
        w = weighted(per, sample["population"], what)
        L.append(f"  All streets the map claims something about, {label}: "
                 + (f"{w[0]:.0%} (95% range {w[1]:.0%}-{w[2]:.0%})" if w else "not yet: every group needs at least one judgement"))
    if any(0 < c["judged"] < 15 for c in per.values()):
        L.append("  Groups with fewer than 15 judgements have wide ranges: read them as a first impression.")
    if unsure:
        L.append("  'Unsure' streets are left out of the percentages, which therefore describe the streets that could be judged.")
    local = accuracy(sample["eindhoven"], verdicts)
    t = collections.Counter()
    for c in local.values():
        t.update(c)
    if t["judged"]:
        L += ["", f"Eindhoven extra set (separate, not part of the figures above): {t['judged']} judged, right {pct(t['right'], t['judged'])}, "
                  f"kind right {pct(t['kind_right'], t['judged'])}"]
    items = sample["main"] + sample["eindhoven"]
    ch = changes(items, verdicts, current)
    L += ["", "Since the sample was drawn (judged streets whose answer changed, both sets)"]
    meaning = {"broke": "was right, now says something else (check these first)", "kind_fixed": "was wrong, kind now matches the note",
               "kind_still_wrong": "was wrong, changed, kind still not the one in the note", "rejudge": "was wrong or partly, changed: judge again",
               "gone": "street no longer in the data"}
    if not any(ch.values()):
        L.append("  none")
    for kind, text in meaning.items():
        if ch[kind]:
            L.append(f"  {len(ch[kind]):>4}  {text}")
            if listing:
                for it, now in ch[kind]:
                    L.append(f"          {it['id']} {it['gemeente']}, {it['street']}: {it['claim']['category']}/{it['claim']['label']} -> "
                             + (f"{now['category']}/{now['label']}" if now else "-"))
    return "\n".join(L)


# ---- command line ----

def rows_now() -> list:
    return json.loads((config.ENRICHED / "streets_final.json").read_text())


def cmd_draw() -> None:
    if (AUDIT / "sample.json").exists():
        sys.exit(f"{AUDIT / 'sample.json'} exists. The sample is fixed: redrawing would orphan the verdicts.")
    sample = draw_sample(rows_now())
    p = provenance.collect()
    sample = {"drawn_from": {"code": p["code"]["commit"], "knowledge": p["knowledge"]["commit"]}, **sample}
    AUDIT.mkdir(parents=True, exist_ok=True)
    (AUDIT / "sample.json").write_text(json.dumps(sample, ensure_ascii=False, indent=1) + "\n")
    (AUDIT / "SHEET.md").write_text(sheet(
        "Accuracy check: main sample", f"{len(sample['main'])} streets from all over the covered area. Start with places you know.",
        sample["main"], lambda it: it["gemeente"]))
    (AUDIT / "SHEET-eindhoven.md").write_text(sheet(
        "Accuracy check: Eindhoven extra", f"{len(sample['eindhoven'])} Eindhoven streets, by buurt. Optional, and reported separately from the main sample.",
        sample["eindhoven"], lambda it: "Eindhoven: " + (it.get("buurt") or "no buurt")))
    print(f"drew {len(sample['main'])} + {len(sample['eindhoven'])} streets into {AUDIT}")


def cmd_score(listing: bool) -> None:
    sample = json.loads((AUDIT / "sample.json").read_text())
    verdicts = {}
    for name in ("SHEET.md", "SHEET-eindhoven.md"):
        try:
            verdicts.update(parse_sheet((AUDIT / name).read_text()))
        except ValueError as e:
            sys.exit(f"{name}: {e}")
    missing = [it["id"] for it in sample["main"] + sample["eindhoven"] if it["id"] not in verdicts]
    if missing:
        sys.exit(f"rows missing from the sheets (was a row edited or deleted?): {', '.join(missing[:10])}")
    print(score_report(sample, verdicts, {key(r): r for r in rows_now()}, listing))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["draw", "score"])
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    cmd_draw() if a.command == "draw" else cmd_score(a.list)


if __name__ == "__main__":
    main()
