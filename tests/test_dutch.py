"""Composed Dutch (src/dutch.py) and the choice of a Wikidata description (src/wikidata_dutch.py)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dutch
import localized
import themes
import wikidata_dutch

labels = {"musician_composer": "composers", "artist_visual": "painters", "river": "rivers"}
one = {"category": "person", "subcategory": "musician_composer"}
mixed = {"category": "mixed", "subthemes": [{"subcategory": s} for s in labels]}
for record, english, nl in ((one, "Mostly composers", "Vooral componisten"),
                            (mixed, "composers, painters and rivers", "componisten, schilders en rivieren"),
                            ({"category": "unclear"}, themes.TOO_FEW, dutch.TOO_FEW)):
    assert themes.compose(record, labels) == english
    assert dutch.theme({**record, "theme": english}, labels) == nl
assert dutch.theme({**mixed, "theme": "Composers, painters and rivers"}, labels) == "Componisten, schilders en rivieren"
assert dutch.theme({**one, "theme": "Composers of the Golden Age"}, labels) is None      # hand-written or published wording

found = {"Bach": {"German composer": {"nl": "Duits componist"}}}
assert dutch.description("German composer", "Bach", "Bach", found) == "Duits componist"
assert dutch.description("German composer (changed)", "Bach", "Bach", found) is None
assert dutch.description("Composer", "Bach", "Bach", found) == "Componist"
assert dutch.description("species of bird", "Wren", "Winterkoning", {}) == "vogelsoort"

streets = {"entity_description_nl": ["eigen tekst", None, None], "entity_description": ["Composer", "Composer", None],
           "entity_label": ["A", "B", None], "category": ["person", "person", None]}
themed = {1: {**one, "theme": "Mostly composers"}, 2: {**one, "theme": localized.Text("Mostly composers", {"nl": "Eigen"})}}
dutch.fill(streets, themed, {}, {}, labels)
assert streets["entity_description_nl"] == ["eigen tekst", "Componist", None]
assert [t["theme"].other["nl"] for t in themed.values()] == ["Vooral componisten", "Eigen"]

themed = {1: {**one, "theme": "Composers of the Golden Age"}}
dutch.fill({"entity_description_nl": [], "entity_description": [], "entity_label": [], "category": []}, themed, {}, {}, labels,
           {"Composers of the Golden Age": {"nl": "Componisten uit de Gouden Eeuw"}})
assert themed[1]["theme"].other["nl"] == "Componisten uit de Gouden Eeuw"

item = {"id": "Q2", "en": "German composer", "nl": "Duits componist"}
assert wikidata_dutch.choose("German composer", [item, {**item, "id": "Q1"}]) == ("Duits componist", "Q1")
assert wikidata_dutch.choose("German composer", [item, {**item, "nl": "anders"}]) is None
assert wikidata_dutch.choose("German painter", [item]) is None
assert wikidata_dutch.choose("German composer", [{**item, "nl": "Wikimedia-doorverwijspagina"}]) is None
assert wikidata_dutch.choose("German composer", [{**item, "nl": "Wales"}]) is None

knowledge_labels = ROOT / "knowledge" / "global" / "theme_labels.json"
if knowledge_labels.exists():
    missing = [k for k in json.loads(knowledge_labels.read_text()) if not k.startswith("_") and k not in dutch.LABELS]
    assert not missing, f"theme labels without Dutch: {missing}"
print("ok")
