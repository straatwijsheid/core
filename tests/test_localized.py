"""Text in several languages: English required; Dutch falls back to English, Frisian to Dutch then English; translations survive a layer round trip."""
import copy
import json

import _fixture  # noqa: F401  (puts src/ on the path and points at the fixture knowledge)
import localized as L

v = L.load({"en": "Seafarers", "nl": "Zeevaarders"})
assert v == "Seafarers" and L.pick(v) == "Seafarers" and L.pick(v, "nl") == "Zeevaarders" and L.pick(v, "fy") == "Zeevaarders"
assert L.pick(L.load({"en": "a", "fy": "c"}), "fy") == "c" and L.pick(L.load({"en": "a", "fy": "c"}), "nl") == "a"
assert L.load("plain") == "plain" and L.load(None) is None
assert L.dump(v) == {"en": "Seafarers", "nl": "Zeevaarders"} and L.dump("x") == {"en": "x"} and L.dump(None) is None
assert L.translations(copy.deepcopy(v)) == {"nl": "Zeevaarders"}
assert not L.translations(v[:3]) and not L.translations(v + "!")
assert L.pick(L.prefixed("P: ", v), "nl") == "P: Zeevaarders"
row = L.flatten({"theme": v, "theme_fy": "stale"}, "theme")
assert row == {"theme": v, "theme_nl": "Zeevaarders"} and json.loads(json.dumps(row))["theme"] == "Seafarers"
assert L.errors({"en": "a", "fy": "b"}) == [] and L.errors("a") == []
assert L.errors({"nl": "a"}) and L.errors({"en": "a", "de": "b"}) and L.errors({"en": "a", "nl": ""})

# a translated description and reason survive writing and reading a layer
import overrides as O

entry = {"gemeente": "Eindhoven", "gemeente_code": "GM0772", "street": "Proefstraat", "category": "thing", "confidence": 0.5,
         "entity_description": L.Text("Plant", {"nl": "Plant", "fy": "Plant"}), "notes": L.prefixed(O.CORRECTION_NOTE, {"en": "why", "nl": "waarom"})}
stored = O._dump_text(dict(entry))
assert stored["entity_description"] == {"en": "Plant", "nl": "Plant", "fy": "Plant"} and stored["notes"]["nl"].endswith("waarom")
back = O._load_text(json.loads(json.dumps(stored)))
assert L.pick(back["notes"], "nl").endswith("waarom") and back["notes"].startswith(O.CORRECTION_NOTE)
assert O._dump_text({"notes": "plain"}) == {"notes": "plain"}
print("ok")

# plant and animal descriptions in Dutch, made from the English the species dictionary writes
from rules import species

assert species.dutch_description(species.description("Betula", "berk"), "Berk") == "Betula"
assert species.dutch_description(species.description("Acer", "ahorn"), "Esdoorn") == "Acer; Nederlandse naam 'ahorn'"
assert species.dutch_description("species of bird", "Kievit") == "vogelsoort"
assert species.dutch_description("Dutch painter", "X") is None and species.dutch_description(None, None) is None
