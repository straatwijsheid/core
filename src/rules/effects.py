"""What replacing a rule layer would do to the map: the guard behind `rules/run.py --apply` (straatwijsheid#83).

A layer written from a rule's proposals can quietly remove or change answers that are already on the map (the saved layers were made by
sequential, partly reviewed runs, and a rule's inputs have changed since). The runner therefore works out, in memory, how the final data
would change and refuses to write when it would get worse or different instead of only better.

  improved   the street's evidence tier gets better (a name is gained, a kind found)
  changed    same tier, a different category, subcategory or name
  worse      the tier gets worse; `lost` of these lose their name
Only `improved` is accepted without `--accept-effects`. With several layers, the guard judges the net result against the data on disk: a street that
one layer makes worse and a later one repairs does not count."""
from __future__ import annotations

from dataclasses import dataclass, field

ANSWER = ("category", "subcategory", "entity_label")
SHOWN = 6          # examples kept per rule and kind


def describe(row: dict) -> str:
    return f"{row['category']}/{row.get('subcategory')}/{row.get('entity_label')} (tier {row['evidence_tier']})"


@dataclass
class Effect:
    improved: int = 0
    changed: int = 0
    worse: int = 0
    lost: int = 0
    examples: list = field(default_factory=list)      # (kind, gemeente, street, before, after), a few of each kind

    @property
    def risky(self) -> int:
        return self.changed + self.worse

    @property
    def total(self) -> int:
        return self.improved + self.changed + self.worse

    def line(self) -> str:
        if not self.total:
            return "  effect on the map: no street changes"
        parts = [f"{self.improved} better tier", f"{self.changed} changed (same tier, different answer)", f"{self.worse} worse tier ({self.lost} lose their name)"]
        return f"  effect on the map: {self.total} street{'s' if self.total != 1 else ''} change{'s' if self.total == 1 else ''}: " + ", ".join(parts)


def compare(before: list[dict], after: list[dict]) -> Effect:
    """How the final data differs; both are lists of final rows with `evidence_tier`."""
    old = {(r["gemeente_code"], r["street"]): r for r in before}
    out = Effect()
    shown = {"changed": 0, "worse": 0}
    for r in after:
        a = old.get((r["gemeente_code"], r["street"]))
        if a is None:
            continue
        if r["evidence_tier"] < a["evidence_tier"]:
            out.improved += 1
            continue
        if r["evidence_tier"] > a["evidence_tier"]:
            kind = "worse"
            out.worse += 1
            out.lost += bool(a.get("entity_label")) and not r.get("entity_label")
        elif any(a.get(f) != r.get(f) for f in ANSWER):
            kind = "changed"
            out.changed += 1
        else:
            continue
        if shown[kind] < SHOWN:
            shown[kind] += 1
            out.examples.append((kind, r["gemeente"], r["street"], describe(a), describe(r)))
    return out
