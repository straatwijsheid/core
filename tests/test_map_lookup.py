"""The name lists the website's contribution form reads (data/lookup/v1/). The form depends on this shape from another repository, so it is a contract.
Run with: .venv/bin/python tests/test_map_lookup.py"""
import json
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import map_data

entries = [{"id": "gm0861", "name": "Veldhoven", "province": "Noord-Brabant"},
           {"id": "gm0772", "name": "Eindhoven", "province": "Noord-Brabant"},
           {"id": "gm0856", "name": "Uden", "province": "Noord-Brabant", "historic": True},
           {"id": "gm0001", "name": "Ámsterdam-Test", "province": "Noord-Holland"}]
names = {"gm0772": ["Kerkstraat", " Kerkstraat ", "'t Staal", "Älberlaan", "Zeelaan", "", None, "Kerkpad"],   # a street and a path may share a name
         "gm0861": ["Dorpsstraat"], "gm0856": []}

files = map_data.lookup_files(entries, names)
assert set(files) == {"gemeenten.json", "streets/gm0772.json", "streets/gm0861.json", "streets/gm0856.json", "streets/gm0001.json"}, set(files)

# the gemeente list: schema 1, sorted by name regardless of accents or case, and the keys the form reads
g = files["gemeenten.json"]
assert g["schema"] == 1 and [x["id"] for x in g["gemeenten"]] == ["gm0001", "gm0772", "gm0856", "gm0861"], g
assert all({"id", "name", "province"} <= x.keys() for x in g["gemeenten"])
assert [x.get("historic") for x in g["gemeenten"]] == [None, None, True, None]        # only set when true

# a street list: schema 1, its own id, every name once, trimmed, no blanks, sorted without regard to case
s = files["streets/gm0772.json"]
assert s == {"schema": 1, "id": "gm0772", "streets": ["'t Staal", "Älberlaan", "Kerkpad", "Kerkstraat", "Zeelaan"]}, s
assert files["streets/gm0856.json"]["streets"] == [] and files["streets/gm0001.json"]["streets"] == []     # no streets is a list, not a missing file

# an entry the form could not use is refused, not written
for bad in ({"id": "GM0772", "name": "x", "province": "y"}, {"id": "../x", "name": "x", "province": "y"},
            {"id": "gm0772", "name": "", "province": "y"}, {"id": "gm0772", "name": "x", "province": ""}):
    try:
        map_data.lookup_files([bad], {})
    except ValueError:
        continue
    raise AssertionError(f"accepted {bad}")

# written as JSON files under data/lookup/v1, byte-for-byte the same on every run, and the folder is rewritten completely
with tempfile.TemporaryDirectory() as d:
    data = Path(d)
    (data / "lookup" / "v1" / "streets").mkdir(parents=True)
    (data / "lookup" / "v1" / "streets" / "gm9999.json").write_text("{}")        # a gemeente that has since been removed
    map_data.write_lookup(data, entries, names)
    root = data / "lookup" / "v1"
    assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()) == sorted(files), "stale list left behind"
    first = {p: p.read_bytes() for p in root.rglob("*.json")}
    map_data.write_lookup(data, entries, names)
    assert first == {p: p.read_bytes() for p in root.rglob("*.json")}
    raw = (root / "streets" / "gm0772.json").read_text(encoding="utf-8")
    assert raw.endswith("\n") and "Älberlaan" in raw and "\\u" not in raw         # readable names, not escapes
    assert json.loads(raw) == s
    assert not list(data.rglob("*.gz"))

# the tier counts for the website's statistics pages (data/stats/v1/), also a contract with the website
prov = {"generated_at": "2026-01-02T03:04:05Z", "code": {"commit": "a", "dirty": False}, "knowledge": {"commit": "b", "dirty": False},
        "osm_snapshots": {}}
rows = [("gm0772", "street", 1), ("gm0772", "street", 1), ("gm0772", "path", 5), ("gm0772", None, 3), ("gm0861", "planned", 2)]
stats = map_data.stats_file(rows, entries, prov)
assert stats["schema"] == 1 and stats["generated_at"] == prov["generated_at"] and "osm_snapshots" not in stats, stats
by_id = {x["id"]: x for x in stats["gemeenten"]}
assert [x["id"] for x in stats["gemeenten"]] == ["gm0001", "gm0772", "gm0856", "gm0861"]
assert by_id["gm0772"]["tiers"] == {"street": [2, 0, 1, 0, 0], "path": [0, 0, 0, 0, 1], "planned": [0] * 5}, by_id["gm0772"]
assert by_id["gm0861"]["tiers"]["planned"] == [0, 1, 0, 0, 0] and by_id["gm0772"]["province"] == "Noord-Brabant"
assert by_id["gm0856"]["tiers"] == {w: [0] * 5 for w in ("street", "path", "planned")}      # no streets is zeros, not a missing entry
for bad in (("gm0772", "canal", 1), ("gm0772", "street", 6)):                              # a street is never silently left out
    try:
        map_data.stats_file([bad], entries, prov)
    except ValueError:
        continue
    raise AssertionError(f"counted {bad}")
# translations: real ones only, for identified streets and themed buurten; Fryslân's descriptions are counted apart for Frisian
fy_entries = [{"id": "gm0772", "name": "Eindhoven", "province": "Noord-Brabant"}, {"id": "gm1900", "name": "Súdwest-Fryslân", "province": "Fryslân"}]
texts = [("gm0772", 1, {"en": "A", "nl": "a"}), ("gm0772", 2, {"en": "A"}), ("gm0772", 5, {"en": "B", "nl": "b"}), ("gm0772", 1, {}),
         ("gm1900", 1, {"en": "A", "fy": "à"}), ("gm1900", 2, {"en": "C"})]
themed = [("gm0772", {"en": "Birds", "nl": "Vogels"}), ("gm1900", {"en": "Trees"})]
stats = map_data.stats_file([], fy_entries, prov, texts, themed)
by_id = {x["id"]: x["texts"] for x in stats["gemeenten"]}
assert by_id["gm0772"] == {"street_descriptions": {"en": 2, "nl": 1, "fy": 0}, "buurt_themes": {"en": 1, "nl": 1, "fy": 0}}, by_id
assert by_id["gm1900"] == {"street_descriptions": {"en": 2, "nl": 0, "fy": 1}, "buurt_themes": {"en": 1, "nl": 0, "fy": 0}}, by_id
assert stats["distinct_descriptions"] == {"all": {"en": 2, "nl": 1}, "fryslan": {"en": 2, "fy": 1}}, stats["distinct_descriptions"]
print("ok")
