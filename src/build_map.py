"""Build an interactive map of Dutch streets colored by naming category,
with buurt polygons showing the detected theme on hover/click.

This is the entry point; the parts are map_data.py (features and data files), map_page.py and map_templates/ (the page), and
map_style.py (colours, sub-groups, wording)."""
import shutil
from pathlib import Path

import folium

import config
import gemeenten
from map_data import build_features, load, write_data, write_stats
from map_page import (DESIGN, MAP_DESCRIPTION, REVIEW_URL, SHEET_BASE, TAGLINE, UNRESOLVED_TEXT, footer, gemeente_panel, legend,
                      icon_head, seo_head, style)
# re-exported: analyze.py, dictionary.py and the tests read these from here
from map_style import CATEGORY_COLORS, RULE_BASIS, SOURCE_LABELS, SUBGROUPS, TRUSTED_ENTITY_SOURCES, subgroup_color
from tiers import TIER_NAMES

DEFAULT_GEMEENTE = config.MAP_DEFAULT_GEMEENTE   # the only gemeente switched on at load; the rest load when ticked


def copy_fonts(to: Path) -> None:
    """The fonts the stylesheet asks for, next to the page (with their licence)."""
    to.mkdir(parents=True, exist_ok=True)
    for f in sorted((DESIGN / "fonts").iterdir()):
        shutil.copy(f, to / f.name)


def main():
    streets, buurten, themes, gemeente_codes, analyzed_gemeenten = load()
    # initial view is a placeholder; the panel's load handler fits to the selected gemeenten
    m = folium.Map(location=[51.44, 5.47], zoom_start=12, tiles=None)
    folium.TileLayer(tiles=config.TILE_URL, attr=config.TILE_ATTRIBUTION, name="basemap", max_zoom=19).add_to(m)   # the provider and its credit are settings (src/config.py)
    m.get_root().title = "Straatwijsheid: " + TAGLINE
    m.get_root().header.add_child(folium.Element(seo_head()))
    m.get_root().header.add_child(folium.Element(icon_head()))
    m.get_root().html.add_child(folium.Element(style()))
    copy_fonts(config.OUTPUT / "assets" / "fonts")

    bfeats, feats, palette, sheets = build_features(streets, buurten, themes, gemeente_codes, analyzed_gemeenten)
    gray_style = {"color": CATEGORY_COLORS["unresolved"], "weight": 1, "opacity": 0.5}
    registry = write_data(streets, buurten, gemeente_codes, bfeats, feats, sheets)

    render = {"palette": palette, "basis": {**SOURCE_LABELS, **RULE_BASIS}, "tiers": {str(k): v for k, v in TIER_NAMES.items()}, "gray": gray_style, "unresolved": UNRESOLVED_TEXT, "sheetBase": SHEET_BASE, "formUrl": REVIEW_URL}
    default = gemeenten.known(DEFAULT_GEMEENTE)
    initial = [default.lower()] if default in gemeente_codes else [g.lower() for g in gemeente_codes]
    m.get_root().html.add_child(folium.Element(gemeente_panel(registry, m.get_name(), render, initial)))
    m.get_root().html.add_child(folium.Element(legend()))
    import provenance
    prov = provenance.write()
    prov_line = provenance.line(prov)
    write_stats(config.OUTPUT / "data", streets, prov)     # the counts behind the website's statistics pages
    m.get_root().html.add_child(folium.Element(footer(prov_line)))

    out_path = config.OUTPUT / "streets_map.html"
    m.save(str(out_path))
    html = out_path.read_text(encoding="utf-8")
    if "<html>" in html:                         # folium writes a bare <html>: declare the language
        out_path.write_text(html.replace("<html>", '<html lang="en">', 1), encoding="utf-8")
    print(f"Wrote {out_path}")

    if config.MAP_RENDERER == "maplibre":        # the tiled map (core#45), the one that is packaged and published; the Leaflet page above is kept until it is removed
        import map_gl
        print(f"Wrote {map_gl.build(feats, bfeats, registry, render, initial, prov_line)}")


if __name__ == "__main__":
    main()
