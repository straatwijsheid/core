"""Dutch for the map's texts that nobody has to write one by one.

A description or buurt theme that already has its own Dutch keeps it. Otherwise, in this order:
  1. plant and animal descriptions (rules/species.py);
  2. PHRASES: a description shared by many namesakes;
  3. knowledge/global/description_translations.json: Wikidata's own Dutch description of the namesake (fetched by wikidata_dutch.py) or our
     translation.
A buurt theme composed from its streets (themes.compose) is composed again in Dutch. A hand-written one has its Dutch in
knowledge/global/theme_translations.json.

Applied when the map is built (map_data.load), so the map and the statistics counts agree. Dutch is looked up by the exact English text:
when the English changes, the text drops back to English instead of showing a stale translation."""
from __future__ import annotations

import knowledge
import localized
from rules import species

PHRASES = {
    'Road named after the place it leads to': 'Weg genoemd naar de plaats waar hij naartoe leidt',
    'Composer': 'Componist',
    'Scientist or inventor': 'Wetenschapper of uitvinder',
    'river in the Netherlands': 'rivier in Nederland',
    'Writer or poet': 'Schrijver of dichter',
    'Painter': 'Schilder',
    'Mythological figure or deity': 'Mythologische figuur of godheid',
    'farm village in the Netherlands': 'boerendorp in Nederland',
    'Astronomy term': 'Begrip uit de sterrenkunde',
    'human settlement in the Netherlands': 'woonplaats in Nederland',
    'river in Germany': 'rivier in Duitsland',
    'lake in the Netherlands': 'meer in Nederland',
    'Dutch writer': 'Nederlands schrijver',
    'Castle or noble estate': 'Kasteel of adellijk landgoed',
    'lake in Netherlands': 'meer in Nederland',
    'village in the Netherlands': 'dorp in Nederland',
    'Dutch politician': 'Nederlands politicus',
    'Musical instrument': 'Muziekinstrument',
    'river in Belgium': 'rivier in België',
    'mountain in South Africa': 'berg in Zuid-Afrika',
    'Dutch statesman': 'Nederlands staatsman',
    'Religious order': 'Religieuze orde',
    'Mineral or gemstone': 'Mineraal of edelsteen',
    'Historic coin': 'Historische munt',
    'Town or village name (street-name theme)': 'Stads- of dorpsnaam (straatnaamthema)',
    'family name': 'familienaam',
    'politician': 'politicus',
    'photographer': 'fotograaf',
    'researcher': 'onderzoeker',
    'village in Súdwest-Fryslân, Netherlands': 'dorp in Súdwest-Fryslân, Nederland',
    'Stream or waterway': 'Beek of waterloop',
    'Dutch architect': 'Nederlands architect',
    'human settlement in Germany': 'woonplaats in Duitsland',
    'City': 'Stad',
    'Dutch/Belgian river or water': 'Nederlandse of Belgische rivier of water',
    'Traditional craft/guild trade': 'Oud ambacht of gildeberoep',
    'Gemstone or mineral': 'Edelsteen of mineraal',
    'Explorer / colonial figure': 'Ontdekkingsreiziger of koloniale figuur',
    'Musical term': 'Muziekterm',
    'Belgian town (street-name theme)': 'Belgische stad (straatnaamthema)',
    'Noble family or house': 'Adellijke familie of huis',
    "fictional character from J.R.R. Tolkien's legendarium": 'personage uit de verhalenwereld van J.R.R. Tolkien',
    'Scientist': 'Wetenschapper',
    'Dutch country estate/castle': 'Nederlands landgoed of kasteel',
    'Dutch Righteous Among the Nations': 'Nederlandse Rechtvaardige onder de Volkeren',
    'Traditional trade': 'Oud beroep',
    'Historic or foreign coin': 'Historische of buitenlandse munt',
}

# Dutch for knowledge/global/theme_labels.json, by the same keys
LABELS = {
    "flora_flower": "bloemen", "flora": "bomen en planten", "flora_herb": "kruiden en specerijen", "flora_food": "fruit en gewassen",
    "fauna": "vogels", "fauna_mammal": "zoogdieren", "fauna_fish": "vissen", "currency": "oude munten",
    "occupation_guild": "ambachten, gilden en ambten", "musician_composer": "componisten", "monarch_statesman": "vorsten en adel",
    "politician_statesman": "politici", "military_naval_or_politician": "admiraals en zeehelden", "military": "leger en Tweede Wereldoorlog",
    "explorer": "ontdekkingsreizigers", "religious": "heiligen en geestelijken", "other": "mensen uit de streek",
    "writer_poet": "schrijvers en dichters", "artist_visual": "schilders", "scientist": "wetenschappers",
    "scientist_physician": "artsen", "aviation_pioneer": "luchtvaartpioniers", "mythological_figure": "mythologische figuren",
    "literary_mythical_figure": "figuren uit de literatuur", "local_landscape_feature": "oude veld-, boerderij- en wegnamen",
    "local_landmark": "bekende plekken en instellingen uit de buurt", "dutch_town": "wegen genoemd naar plaatsen in de buurt",
    "dutch_region": "Nederlandse streken", "river": "rivieren", "castle_estate": "adellijke huizen en landgoederen",
    "foreign_town": "buitenlandse plaatsen", "country": "landen en streken", "lake": "meren", "instrument": "muziekinstrumenten",
    "astronomy": "sterrenkunde", "technology_term": "techniek en gereedschap", "architecture_term": "boerderij- en bouwtermen",
    "development_concept": "algemene nieuwbouwtermen", "organization": "organisaties", "religious_order": "kloosterorden",
    "legal_scholar": "rechtsgeleerden",
    # kinds that have no English label yet, so the English theme shows the key itself
    "unspecified_individual": "personen over wie niets bekend is", "village": "dorpen", "human settlement": "woonplaatsen",
    "city": "steden", "town": "plaatsen", "mountain": "bergen", "physician_medical": "artsen", "engineer": "ingenieurs",
    "athlete": "sporters", "archaeology_term": "termen uit de archeologie", "fauna_butterfly": "vlinders", "mineral": "mineralen",
    "vessel_type": "scheepstypen", "alpine_geography": "plekken in de Alpen", "region": "streken", "south_africa": "Zuid-Afrika",
    "fungus": "paddenstoelen", "sport": "sport", "occupation_guild_textile": "textielambachten",
    "dutch_east_indies": "Nederlands-Indië", "infrastructure": "infrastructuur",
    "fiction_title_or_motif": "titels en motieven uit de fictie", "human_rights_activist": "mensenrechtenactivisten",
}
TOO_FEW = "Te weinig straten met een naam om een thema te herkennen"


def fetched() -> dict:
    """{namesake: {English description: {"nl": ..., "wikidata": qid}}}"""
    return knowledge.read_json(knowledge.global_dir() / "description_translations.json", {})


def written() -> dict:
    """{English hand-written buurt theme: {"nl": ...}}"""
    return knowledge.read_json(knowledge.global_dir() / "theme_translations.json", {})


def description(english: str, entity: str | None, shown_name: str | None, found: dict) -> str | None:
    return species.dutch_description(english, shown_name) or PHRASES.get(english) or found.get(entity or "", {}).get(english, {}).get("nl")


def theme(record: dict, labels: dict) -> str | None:
    """The Dutch for a derived buurt theme; None when its wording is not the one composed from the record (hand-written, or published by
    the gemeente), or a label has no Dutch yet. `labels` are the English ones."""
    import themes
    try:
        composed, stored = themes.compose(record, labels), str(record["theme"])
        if composed.lower() != stored.lower():      # older builds capitalised a mixed theme
            return None
        if record["category"] == "unclear":
            return TOO_FEW
        if record["category"] != "mixed":
            return f"Vooral {LABELS[record['subcategory']]}"
        names = [LABELS[s["subcategory"]] for s in record["subthemes"][:3]]
    except KeyError:
        return None
    text = ", ".join(names[:-1]) + " en " + names[-1] if len(names) > 1 else names[0]
    return text[0].upper() + text[1:] if stored[0].isupper() else text


def fill(streets, themed: dict, names: dict, found: dict, labels: dict, themes_written: dict | None = None) -> None:
    """Adds the missing Dutch to the map's streets (`entity_description_nl`) and buurt themes (`theme`, as localized.Text)."""
    column = []
    for have, english, entity, category in zip(streets["entity_description_nl"], streets["entity_description"],
                                               streets["entity_label"], streets["category"]):
        if not (isinstance(have, str) and have) and isinstance(english, str) and english:
            entity = entity if isinstance(entity, str) else None
            shown = names.get(category, {}).get(entity, {}).get("nl", entity)
            have = description(english, entity, shown, found)
        column.append(have)
    streets["entity_description_nl"] = column
    for record in themed.values():
        have = localized.translations(record["theme"])
        if not have.get("nl") and (nl := (themes_written or {}).get(str(record["theme"]), {}).get("nl") or theme(record, labels)):
            record["theme"] = localized.Text(record["theme"], {**have, "nl": nl})
