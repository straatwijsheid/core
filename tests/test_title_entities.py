"""A title-prefixed street keeps a Wikidata namesake only if it can be the person. Run with: .venv/bin/python tests/test_title_entities.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from reconcile import plausible_person_entity, reconcile
from tiers import evidence_tier

# descriptions Wikidata gave for streets named after a person, none of them that person
OBJECTS = [
    "painting by onbekend", "painting attributed to Aertgen Claesz. van Leyden", "photograph by Flip Schulke (American, 1930–2008) (2015.364)",
    "statue by Toon Dupuis", "book by Anton Roothaert", "passengers ship built in 2004", "ship built in 1947", "primary school",
    "school in Oosterhout, Netherlands", "bridge in Amsterdam, Netherlands", "bridge in Netherlands", "port in Rotterdam", "church in Hoegaarden, Belgium",
    "house in Breda, Netherlands", "museum in Netherlands", "former hotel-restaurant in Valkenburg aan de Geul, Netherlands",
    "former monastery in Hulst, the Netherlands", "country on the Caribbean island of Saint Martin, part of the Kingdom of the Netherlands", "sea",
    "section of Zoersel, Belgium", "species of insect", "species of plant", "apple cultivar",
    "Decoration of merit issued by the province of North-Brabant", "head of government of Erp, Netherlands",
]
# people whose descriptions use the same words, and two correct namesakes that are not people
KEPT = [
    "Dutch painter (1670–1728)", "book publisher, engraver, printseller", "sea captain and explorer", "shipowner and politician (1840-1911)",
    "ship builder from Dordrecht", "school teacher and writer", "Church Father and bishop", "bishop of Maastricht (635-705)",
    "Belgian sculptor of busts and statues", "Dutch military commander (1765-1849)", "Duke of Brabant (1275-1312)",
    "fictional character created by Jules Verne", "military unit",
]
for d in OBJECTS:
    assert not plausible_person_entity("Naam", d), d
for d in KEPT:
    assert plausible_person_entity("Naam", d), d

# through the pipeline: the object is dropped, the street stays a person (known from its title) and is asked about again
street = "Burgemeester Smitstraat"
hit = {"street": street, "core_name": "Burgemeester Smit", "wikidata_label": "Burgemeester Smit", "wikidata_description": "painting by Serob Darbinian",
       "category": "thing", "subcategory": None, "confidence": 0.65, "source": "wikidata_thing_match"}
row = reconcile([hit], {street: [{"gemeente": "Waalwijk", "gemeente_code": "GM0867", "buurt": "B"}]}, {})[0]
assert (row["category"], row["source"], row["entity_label"], row["entity_description"], evidence_tier(row)) == ("person", "title_heuristic", None, None, 3), row
print("ok")
