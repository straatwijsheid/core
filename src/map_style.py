"""How a classification is shown on the map: category colours, the legend's sub-groups, the wording of each source, and which sources
are trusted enough to present a namesake as identified."""


CATEGORY_COLORS = {
    "person": "#2563eb",     # blue
    "place": "#16a34a",      # green
    "thing": "#ea580c",      # orange
    "mixed": "#9333ea",      # purple
    "unresolved": "#9ca3af", # gray
    "unclear": "#9ca3af",
}


# The ~50 raw subcategories are too many to show distinctly without the map
# (and its legend) turning into visual noise. Bucket them into a handful of
# meaningful groups per top-level category, each rendered as a shade of that
# category's base hue -- close enough in color to still read as "person" /
# "place" / "thing" at a glance, distinct enough to tell the groups apart.
SUBGROUPS = {
    "person": [
        ("Arts (visual, sculpture, music)", "#1e3a8a",
         {"artist_visual", "artist_visual_sculptor", "musician_composer"}),
        ("Writers & legendary figures", "#2563eb",
         {"writer_poet", "mythological_figure", "literary_mythical_figure"}),
        ("Science & scholarship", "#3b82f6",
         {"scientist", "scientist_physician", "scientist_engineer", "engineer",
          "physician_medical", "legal_scholar", "cartographer", "aviation_pioneer",
          "architect_or_historian"}),
        ("Statesmen & military", "#60a5fa",
         {"monarch_statesman", "politician_statesman", "military",
          "military_naval_or_politician", "mayor_local", "boer_war_figure",
          "statesman_liberator", "industrialist_philips", "philips_engineer",
          "explorer", "activist", "human_rights_activist"}),
        ("Religious figures", "#93c5fd", {"religious"}),
        ("Other / unspecified", "#bfdbfe",
         {"other", "unspecified_individual", None}),
    ],
    "place": [
        ("Towns & regions", "#14532d",
         {"foreign_town", "foreign_town_wwii", "dutch_region", "dutch_town",
          "village", "city", "town", "country", "human settlement",
          "south_africa", "dutch_east_indies", "alpine_geography"}),
        ("Castles & estates", "#16a34a", {"castle_estate", "estate_feature"}),
        ("Natural features", "#22c55e",
         {"river", "mountain", "lake", "local_landscape_feature"}),
        ("Biblical & mythological", "#4ade80", {"biblical", "mythological"}),
        ("Local landmarks", "#86efac", {"local_landmark", None}),
    ],
    "thing": [
        ("Flora", "#7c2d12",
         {"flora", "flora_flower", "flora_herb", "flora_food", "wood_type", "fungus"}),
        ("Fauna", "#c2410c",
         {"fauna", "fauna_butterfly", "fauna_mammal", "fauna_fish", "fauna_and_flora"}),
        ("Culture & craft", "#ea580c",
         {"instrument", "occupation_guild", "occupation_guild_textile",
          "fiction_title_or_motif", "sport", "currency", "dynasty",
          "architecture_term", "archaeology_term"}),
        ("Science & technology", "#fb923c",
         {"astronomy", "technology_term", "mineral", "industrial_philips_term",
          "infrastructure", "vessel_type"}),
        ("Development / other", "#fed7aa",
         {"development_concept", "local_landscape_feature", "local_landmark",
          "dutch_east_indies", "mythological", "military", None}),
    ],
}


def subgroup_color(category: str, subcategory) -> tuple[str, str]:
    """Returns (group_label, color) for a (category, subcategory) pair,
    falling back to the flat category color when category itself isn't
    one of person/place/thing (mixed, unresolved, unclear)."""
    groups = SUBGROUPS.get(category)
    if not groups:
        return category, CATEGORY_COLORS.get(category, "#9ca3af")
    for label, color, members in groups:
        if subcategory in members:
            return label, color
    # subcategory exists but wasn't anticipated in the grouping -- fall back
    # to the category's own base color rather than silently drop it
    return "Other / unspecified", CATEGORY_COLORS.get(category, "#9ca3af")


SOURCE_LABELS = {
    "wikidata": "Wikidata match",
    "wikidata_unconfirmed": "automatic Wikidata match, unconfirmed (the name could also mean someone or something else)",
    "wikidata_surname_only": "Wikidata (surname only, individual not identified)",
    "buurt_theme_override": "inferred from neighborhood theme (overrode a weaker individual match)",
    "buurt_theme_fallback": "inferred from neighborhood theme (no individual match found)",
    "title_heuristic": "inferred from a person-title prefix in the name",
    "wikidata_weak_match": "Wikidata (weak/unreliable match)",
    "wikidata_low_similarity": "Wikidata (low-confidence match)",
    "wikidata_no_match": "no match found",
    "surname_unsupported": "Wikidata surname match rejected (no corroborating evidence)",
    "number_only": "the name is only a number",
    "web_search": "individually researched via web search",
    "gemeente_data": "the gemeente's own published street name data",
    "osm_etymology": "OpenStreetMap name:etymology tag, resolved via Wikidata",
    "claude_knowledge": "individually researched from general knowledge (not web-verified)",
}

# The "Basis" text of an answer a rule derived: not a source (the row's source stays), see map_data.basis
RULE_BASIS = {"rule": "derived from the name by an automatic rule (not individually researched)"}


# reconcile only keeps a plausible person for title_heuristic rows
TRUSTED_ENTITY_SOURCES = {"wikidata", "wikidata_unconfirmed", "wikidata_surname_only", "web_search", "osm_etymology", "claude_knowledge", "title_heuristic", "gemeente_data"}
