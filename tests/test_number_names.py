"""Run with: .venv/bin/python tests/test_number_names.py   (no build needed)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from reconcile import is_number_only, reconcile
from tiers import evidence_tier
from names.candidates import _wikidata_candidate


def hit(street):
    return {"street": street, "core_name": street, "wikidata_qid": "Q19108", "wikidata_label": street,
            "wikidata_description": "natural number", "category": "thing", "subcategory": None, "confidence": 0.65, "source": "wikidata_thing_match"}


assert all(is_number_only(n) for n in ["9", "16", "12a", "7 B", " 3 "])
assert not any(is_number_only(n) for n in ["A", "2e Hambaken", "Plein 1944", "1 Mei", "N279", "5 Meiplein", "Weg 3", "12ab"])

where = {n: [{"gemeente": "Eindhoven", "gemeente_code": "GM0772", "buurt": "Bergen"}] for n in ["9", "Plein 1944"]}
strong_theme = {("GM0772", "Bergen"): {"theme": "Composers", "category": "person", "subcategory": "musician_composer", "confidence": 0.95}}
for themes in ({}, strong_theme):                          # a strong buurt theme must not turn a number into a composer
    row = reconcile([hit("9")], where, themes)[0]
    assert (row["category"], row["source"], row["entity_label"], evidence_tier(row)) == ("unresolved", "number_only", None, 5), row
assert reconcile([hit("Plein 1944")], where, {})[0]["source"] != "number_only"      # a number inside a name is not the case
assert _wikidata_candidate(hit("9")) is None and _wikidata_candidate(hit("Saturnusweg")) is not None
print("ok")
