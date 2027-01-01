"""Build an interactive map of Dutch streets colored by naming category,
with buurt polygons showing the detected theme on hover/click.

This is the entry point; the parts are map_data.py (features, search index and data files), map_gl.py, tiles.py, map_page.py and
map_templates/ (the page and its tiles), and map_style.py (colours, sub-groups, wording)."""
import config
import gemeenten
import map_gl
import provenance
from map_data import build_features, load, write_data, write_stats
from map_page import MAP_DESCRIPTION, REVIEW_URL, SHEET_BASE, TAGLINE, UNRESOLVED_TEXT
# re-exported: analyze.py, dictionary.py and the tests read these from here
from map_style import CATEGORY_COLORS, RULE_BASIS, SOURCE_LABELS, SUBGROUPS, TRUSTED_ENTITY_SOURCES, subgroup_color
from tiers import TIER_NAMES

DEFAULT_GEMEENTE = config.MAP_DEFAULT_GEMEENTE   # the only gemeente switched on at load


def main():
    streets, buurten, themes, gemeente_codes, analyzed_gemeenten = load()
    bfeats, feats, palette, sheets = build_features(streets, buurten, themes, gemeente_codes, analyzed_gemeenten)
    registry, search = write_data(streets, buurten, gemeente_codes, sheets)

    render = {"palette": palette, "basis": {**SOURCE_LABELS, **RULE_BASIS}, "tiers": {str(k): v for k, v in TIER_NAMES.items()}, "unresolved": UNRESOLVED_TEXT, "sheetBase": SHEET_BASE, "formUrl": REVIEW_URL}
    default = gemeenten.known(DEFAULT_GEMEENTE)
    initial = [default.lower()] if default in gemeente_codes else [g.lower() for g in gemeente_codes]
    prov = provenance.write()
    write_stats(config.OUTPUT / "data", streets, buurten, themes, prov)     # the counts behind the website's statistics pages
    print(f"Wrote {map_gl.build(feats, bfeats, search, registry, render, initial, provenance.line(prov))}")


if __name__ == "__main__":
    main()
