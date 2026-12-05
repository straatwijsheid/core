"""One finer type per person (core#74): the occupation tables and the choice among several roles, shared by the OpenStreetMap path
(osm_etymology.classify_entity) and the Wikidata name-match path (rules/finer_type.py).

A person with several occupations used to get the first bucket in a dict (name-match path) or the first in a fixed PRIORITY (OpenStreetMap path):
a composer who was also a teacher became a scientist, a poet who was also a priest a priest. Now the description's first role breaks the tie
("Dutch composer, music critic and teacher" is a composer), as long as the occupations support it; without a role in the description the PRIORITY decides."""
from __future__ import annotations

import re

OCCUPATION = {   # occupation (P106) -> subcategory
    "Q82955": "politician_statesman", "Q372436": "politician_statesman", "Q193391": "politician_statesman", "Q189290": "military",
    "Q47064": "military", "Q1028181": "artist_visual", "Q1281618": "artist_visual", "Q483501": "artist_visual", "Q36180": "writer_poet",
    "Q49757": "writer_poet", "Q482980": "writer_poet", "Q6625963": "writer_poet", "Q36834": "musician_composer", "Q639669": "musician_composer",
    "Q158852": "musician_composer", "Q901": "scientist", "Q169470": "scientist", "Q593644": "scientist", "Q170790": "scientist",
    "Q205375": "scientist", "Q81096": "scientist", "Q39631": "scientist_physician", "Q42973": "architect_or_historian", "Q201788": "architect_or_historian",
    "Q11900058": "explorer", "Q131524": "explorer", "Q33999": "other", "Q250867": "religious", "Q42603": "religious", "Q1234713": "religious",
    "Q43115": "religious", "Q116": "monarch_statesman", "Q2259532": "monarch_statesman", "Q12097": "monarch_statesman", "Q4964182": "writer_poet",
    "Q1930187": "writer_poet", "Q40348": "legal_scholar", "Q185351": "legal_scholar", "Q2095549": "aviation_pioneer", "Q16533": "legal_scholar",
}
PRIORITY = ["monarch_statesman", "religious", "military", "musician_composer", "artist_visual", "writer_poet", "scientist", "scientist_physician",
            "explorer", "architect_or_historian", "legal_scholar", "politician_statesman", "aviation_pioneer", "other"]

# the role words of a Wikidata description, by subcategory; the earliest one in the text that the occupations also support wins
ROLE_WORDS = {
    "musician_composer": r"composer|musician|singer|conductor|pianist|violinist|organist|songwriter|bandleader",
    "artist_visual": r"painter|sculptor|artist|engraver|draftsman|illustrator|photographer|printmaker|ceramicist",
    "writer_poet": r"writer|poet|author|novelist|playwright|dramatist|essayist|journalist|translator",
    "architect_or_historian": r"architect|historian|archivist",
    "scientist_physician": r"physician|doctor|psychiatrist|surgeon|pharmacist",
    "scientist": r"scientist|mathematician|physicist|astronomer|chemist|biologist|botanist|zoologist|geologist|philosopher|economist|inventor|engineer|linguist|geographer|cartographer",
    "legal_scholar": r"lawyer|jurist|judge|legal scholar|notary",
    "politician_statesman": r"politician|statesman|president|prime minister|minister|mayor|diplomat|resistance fighter|governor",
    "monarch_statesman": r"king|queen|emperor|empress|duke|duchess|prince|princess|count|countess|monarch|sultan|pharaoh",
    "military": r"general|officer|military|admiral|soldier|commander|naval",
    "religious": r"saint|bishop|priest|pope|missionary|monk|nun|cardinal|abbot|abbess|preacher|pastor",
    "explorer": r"explorer|navigator|seafarer|traveller|traveler|conquistador|sailor",
    "aviation_pioneer": r"aviator|pilot|aviation|aeronaut",
}


def person_subcategory(occupations, description: str = "", qid: str | None = None) -> str:
    """The finer type of a person: from `occupations` (Wikidata P106 ids) and the English description.
    Several occupations: the description's first role among them; none in the text: PRIORITY. No occupation known: the description alone."""
    subs = {OCCUPATION[o] for o in occupations or [] if o in OCCUPATION}
    desc = (description or "").lower()
    first = None
    for sub, words in ROLE_WORDS.items():
        m = re.search(rf"\b(?:{words})\b", desc)
        if m and (first is None or m.start() < first[0]):
            first = (m.start(), sub)
    if first and (not subs or first[1] in subs):
        return first[1]
    for sub in PRIORITY:
        if sub in subs:
            return sub
    return "other"
