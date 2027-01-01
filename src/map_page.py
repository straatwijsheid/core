"""Parts of the map's page: the head tags, the panel, the legend and the footer. Markup, style and script are files in src/map_templates/;
this module fills their __PLACEHOLDERS__."""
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


DESIGN = Path(__file__).resolve().parent / "map_design"    # tokens and fonts vendored from the website (vendor_design.py)


def icon_head() -> str:
    return f'<meta name="theme-color" content="#0b5aa6">\n<link rel="icon" href="{SITE_URL}favicon.svg" type="image/svg+xml">\n'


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


def panel_markup(registry: list[dict], initial: list[str]) -> str:
    """The map's controls as markup: a compact card (search and a removable tag per shown gemeente), the full gemeente list and the layer
    switches (each opened on request), and the card a tap shows on a buurt that is not shown."""
    rows = "".join(
        f'''<div class="gm-row"><label><input type="checkbox" class="gm-check" autocomplete="off" data-g="{g["id"]}"{" checked" if g["id"] in initial else ""}>
        {escape(g["name"], quote=False)} <span class="gm-count" data-g="{g["id"]}" data-i18n="list.count" data-n="{g["streets"]}">{g["streets"]:,} streets</span></label>
        <a href="#" class="gm-only" data-g="{g["id"]}" data-i18n="list.only">only</a></div>'''
        for g in registry
    )
    return template("panel.html").replace("__SITE_URL__", SITE_URL).replace("__COUNT__", str(len(registry))).replace("__ROWS__", rows)


def legend() -> str:
    def subgroup_rows(category):
        return "".join(
            f'<div class="sw-sub"><span style="color:{color};">&#9632;</span> <span data-i18n="sub.{escape(label)}">{label}</span></div>'
            for label, color, _ in SUBGROUPS[category]
        )

    page = template("legend.html").replace("__TAGLINE__", TAGLINE).replace("__REVIEW_URL__", REVIEW_URL)
    for category in ("person", "place", "thing"):
        page = page.replace(f"__{category.upper()}_ROWS__", subgroup_rows(category))
    return page


def footer(provenance_line: str) -> str:
    return template("footer.html").replace("__PROVENANCE__", provenance_line)
