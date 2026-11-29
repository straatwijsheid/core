"""The map's page: the head tags, the panel, the legend and the footer. Markup, style and script are files in src/map_templates/;
this module fills their __PLACEHOLDERS__."""
import json
from html import escape
from pathlib import Path

import config
from map_style import SUBGROUPS

TEMPLATES = Path(__file__).resolve().parent / "map_templates"
TAGLINE = "Where the streets have a name"
MAP_URL = "https://maps.straatwijsheid.nl/"
SITE_URL = "https://straatwijsheid.nl/"
MAP_DESCRIPTION = ("An open map of what Dutch streets are named after: a person, a place or a thing. "
                   "Search a street or browse by gemeente, with the evidence behind every answer.")
REVIEW_URL = config.GUIDE_URL                    # the website's Take part page (one setting, src/config.py)
SHEET_BASE = "https://github.com/straatwijsheid/knowledge/blob/main/"      # + a registry entry's `rv` + #anchor
UNRESOLVED_TEXT = "Where the streets have no (known) name: origin not identified, no confident match found"


def template(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


def seo_head() -> str:
    """Description, canonical URL and Open Graph tags for the map page (search engines and link previews).
    Deliberately no Twitter/X tags."""
    d = escape(MAP_DESCRIPTION, quote=True)
    return (f'<meta name="description" content="{d}">\n'
            f'<link rel="canonical" href="{MAP_URL}">\n'
            '<meta property="og:type" content="website">\n'
            '<meta property="og:site_name" content="Straatwijsheid">\n'
            f'<meta property="og:title" content="Straatwijsheid: {escape(TAGLINE)}">\n'
            f'<meta property="og:description" content="{d}">\n'
            f'<meta property="og:url" content="{MAP_URL}">\n'
            f'<meta property="og:image" content="{SITE_URL}og.png">\n')


def gemeente_panel(registry: list[dict], map_name: str, render: dict, initial: list[str]) -> str:
    """Top-right control: multi-select checkboxes per gemeente (with an 'only' shortcut)
    plus on/off toggles for the street and buurt layers. A gemeente's data lives in its own
    script file (data/gm####.js, named by CBS code) that is fetched the first time it is switched on; it then
    owns one street and one buurt FeatureGroup that toggling adds/removes. The view refits
    to whatever is selected."""
    rows = "".join(
        f'''<div class="gm-row"><label><input type="checkbox" class="gm-check" autocomplete="off" data-g="{g["id"]}"{" checked" if g["id"] in initial else ""}>
        {g["name"]} <span class="gm-count" data-g="{g["id"]}">{g["streets"]:,} streets</span></label>
        <a href="#" class="gm-only" data-g="{g["id"]}">only</a></div>'''
        for g in registry
    )
    js_registry = json.dumps([
        {k: g[k] for k in ("id", "name", "bounds", "rv") if k in g} for g in registry
    ])
    page = template("panel.html").replace("__STYLE__", template("panel.css")).replace("__SCRIPT__", template("panel.js"))
    return page.replace("__ROWS__", rows).replace("__MAP__", json.dumps(map_name)).replace("__REGISTRY__", js_registry)\
        .replace("__RENDER__", json.dumps(render, separators=(",", ":"), ensure_ascii=False)).replace("__INITIAL__", json.dumps(initial))


def legend() -> str:
    def subgroup_rows(category):
        return "".join(
            f'<div style="margin:2px 0 2px 14px;"><span style="color:{color};">&#9632;</span> {label}</div>'
            for label, color, _ in SUBGROUPS[category]
        )

    page = template("legend.html").replace("__TAGLINE__", TAGLINE).replace("__REVIEW_URL__", REVIEW_URL)
    for category in ("person", "place", "thing"):
        page = page.replace(f"__{category.upper()}_ROWS__", subgroup_rows(category))
    return page


def footer(provenance_line: str) -> str:
    return template("footer.html").replace("__PROVENANCE__", provenance_line)
