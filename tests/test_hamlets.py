"""The hamlet_names rule. No network and no data files. Run: python tests/test_hamlets.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shapely.geometry import LineString  # noqa: E402

import overrides  # noqa: E402
from rules import hamlets as H  # noqa: E402
from tiers import evidence_tier  # noqa: E402

# a road word may follow the name; a field word may not
assert "midbuul" in H.name_forms("Midbuulweg")
assert "vorst" in H.name_forms("De Vorst") and "devorst" in H.name_forms("De Vorst")
assert "havelt" in H.name_forms("Havelt-Pad")
assert "winkel" not in H.name_forms("Winkelakker") and "brem" not in H.name_forms("Bremakker")


def line(x0, x1):
    return LineString([(x0, 0), (x1, 0)])


def hamlet(name, x, kind="place=hamlet", ident="n1"):
    return {"name": name, "kind": kind, "x": x, "y": 0, "id": ident}


streets = [(("G", "Elzen"), line(0, 100)), (("G", "Elzenweg"), line(5000, 5100)), (("G", "Broekweg"), line(900, 3000))]
found = H.matches(streets, [hamlet("Elzen", 150), hamlet("Elzen", 120, ident="n2"), hamlet("Broek", 0), hamlet("Elzen", 5050, "natural=water")])
assert set(found) == {("G", "Elzen"), ("G", "Broekweg")}, found                       # Elzenweg: only water is near it
assert found[("G", "Elzen")][1]["id"] == "n2" and round(found[("G", "Elzen")][0]) == 20   # the nearest hamlet
assert round(found[("G", "Broekweg")][0]) == 900                                      # measured to the nearest point of the road


def row(street, category="thing", sub="flora", label="Alder", source="claude_knowledge"):
    r = {"gemeente_code": "G", "street": street, "category": category, "subcategory": sub, "entity_label": label, "source": source, "notes": ""}
    r["evidence_tier"] = evidence_tier(r)
    return r


(o,) = H.decide([row("Elzen")], found)
assert (o.category, o.subcategory, o.entity_label, o.source, o.confidence) == ("place", "local_landscape_feature", "Elzen", "osm_place", 0.75)
assert o.source_url == "https://www.openstreetmap.org/node/2"
assert "Replaces another reading of the name: thing 'Alder'." in o.notes and "first is not known" in o.notes
record = dict(o.__dict__, gemeente_code="G", street="Elzen")
assert evidence_tier(record) == 2                                                  # the wording must not make it tier 4

# same answer already there: same structure, nothing "replaced"; a landmark stays a landmark
(o,) = H.decide([row("Elzen", "place", "local_landmark", "Elzen", "osm_place")], found)
assert o.subcategory == "local_landmark" and "Replaces" not in o.notes
# no name yet
(o,) = H.decide([row("Elzen", "place", "local_landscape_feature", None)], found)
assert o.entity_label == "Elzen" and "Replaces" not in o.notes
# a tier-1 Wikidata match is replaced too, even with the same name (it can be a namesake village far away)
assert H.decide([row("Elzen", "place", "village", "Elzen", "wikidata")], found)
assert H.decide([row("Elzen", "place", "village", "Elsene", "wikidata")], found)
# the hamlet is itself named like a road
assert "may take its name from a road" in H.notes_for(row("Heuvelstraat"), "Heuvelstraat", 11, 1)
assert "2 streets within 1 km" in H.notes_for(row("Elzen"), "Elzen", 1, 2)
assert not H.decide([row("Elders")], found)

# precedence: above osm_places, below the street's own OSM tag and reviewed corrections
p = overrides.PRECEDENCE
assert p.index("osm_places") < p.index("hamlet_names") < p.index("osm_etymology") < p.index("corrections")
print("ok")

# the street's own OSM tag still upgrades a hamlet reading of the same name to tier 1
from rules import osm  # noqa: E402
from rules.base import Context  # noqa: E402

osm._wikidata_qids = lambda: {}
tag = {"gemeente_code": "G", "street": "Elzen", "via": "wikidata", "items": [{"qid": "Q1", "label": "Elzen", "description": "hamlet", "category": "place", "subcategory": "dutch_town"}]}
(o,) = H.decide([row("Elzen")], found)
below = dict(row("Elzen", "place", o.subcategory, "Elzen", "osm_place"), entity_description=o.entity_description)
(tagged,) = osm.propose(Context(streets=[], final=[below]), [tag])
assert tagged.source == "osm_etymology" and tagged.entity_label == "Elzen"
assert osm.propose(Context(streets=[], final=[dict(below, entity_description="something else")]), [tag])[0].source == "osm_etymology"   # any tier-2 answer with the same label is promoted too (core#83)
print("ok")
