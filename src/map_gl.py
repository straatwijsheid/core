"""The map (core#45): a static MapLibre site in build/output/maplibre/.

  index.html            the page: markup, style and script from src/map_templates/gl/, with its settings inline
  tiles/map.pmtiles     streets and buurten (tiles.py); the page asks for it with ?v=<content hash>
  data/search.json      names for the search box, read when it is first used
  data/search/          where each of those names is, one file per gemeente, read when a result is chosen
  assets/vendor/        MapLibre GL JS and PMTiles at pinned versions, with their licences (src/map_vendor/)
  assets/fonts/         the fonts the stylesheet asks for
  data/stats/           the tier counts per gemeente the website's statistics pages are built from
  data/lookup/          the name lists the website's contribution form reads (unchanged contract)
  PROVENANCE.json

It needs a web server that answers range requests (src/serve.py locally), so it cannot be opened from disk."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from html import escape
from pathlib import Path

import config
import map_page
import provenance
import tiles
from map_style import SUBGROUPS

VENDOR = Path(__file__).resolve().parent / "map_vendor"
TEMPLATES = map_page.TEMPLATES / "gl"
SITE_DIR = "maplibre"                 # under config.OUTPUT


def search_files(index: dict, site_data: Path) -> str:
    """Writes the search index (from write_data) in two parts, so that typing needs the names only:

      search.json        one [gemeente id, version, street names, way classes, buurt names] per gemeente; names are joined by newlines,
                         the way classes are one character per street ("-" for an ordinary one). Read when the search box is first used.
      search/<id>.json   {"s": [[south, west, north, east]], "b": [...]} in the order of those names. Read when a result is chosen.

    Returns the address the page asks for search.json with; `version` does the same for the box files."""
    parts = {}                                    # gemeente id -> kind -> its rows, in the index's order
    for kind in "sb":
        for row in index[kind]:
            if "\n" in row[0]:
                raise SystemExit(f"a name with a line break cannot go in the search index: {row[0]!r}")
            parts.setdefault(row[1], {"s": [], "b": []})[kind].append(row)

    def write(path: Path, payload) -> str:
        text = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]

    names = []
    for gid, rows in parts.items():
        version = write(site_data / "search" / f"{gid}.json", {kind: [r[2:6] for r in rows[kind]] for kind in "sb"})
        names.append([gid, version, "\n".join(r[0] for r in rows["s"]), "".join(r[6] or "-" for r in rows["s"]),
                      "\n".join(r[0] for r in rows["b"])])
    return f"data/search.json?v={write(site_data / 'search.json', names)}"


def strings(render: dict) -> dict:
    """strings.json with the English of the wording that lives in Python (tiers, basis, legend groups, tagline) put in."""
    table = json.loads(map_page.template("strings.json"))
    english = {"tagline": map_page.TAGLINE, "unresolved": render["unresolved"],
               **{f"tier.{k}": v for k, v in render["tiers"].items()}, **{f"basis.{k}": v for k, v in render["basis"].items()},
               **{f"sub.{label}": label for groups in SUBGROUPS.values() for label, _, _ in groups}}
    for key, text in english.items():
        table.setdefault(key, {})["en"] = text
    return table


def page(registry: list[dict], render: dict, initial: list[str], archive: str, archive_bytes: int, search: str, provenance_line: str) -> str:
    """The page with its placeholders filled. `archive` is the tile file's path relative to the page, `archive_bytes` its size, by which
    the page knows that the file it is reading is still the one it was built with."""
    settings = {"gemeenten": [{k: g[k] for k in ("id", "name", "streets", "bounds", "rv", "cr") if k in g} for g in registry],
                "initial": initial, "strings": strings(render), "archive": archive, "archiveBytes": archive_bytes, "streetZoom": tiles.STREET_ZOOM,
                "search": search,
                "basemap": {"url": config.TILE_URL, "credit": config.TILE_ATTRIBUTION},
                **{k: render[k] for k in ("sheetBase", "formUrl")}}
    # "</" cannot appear inside the inline JSON, or a name could end the script element
    data = json.dumps(settings, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    markup = map_page.panel_markup(registry, initial) + map_page.legend() + map_page.footer(escape(provenance_line).replace(provenance.GEMEENTE_SLOT, '<span class="sw-gm-credit"></span>'))
    style = "".join(p.read_text(encoding="utf-8") for p in (map_page.DESIGN / "fonts.css", map_page.DESIGN / "tokens.css",
                                                            map_page.TEMPLATES / "map.css", TEMPLATES / "map.css"))
    fill = {"__TITLE__": "Straatwijsheid: " + map_page.TAGLINE, "__HEAD__": map_page.seo_head() + map_page.icon_head(),
            "__STYLE__": style, "__SCRIPT__": map_page.template("i18n.js") + map_page.template("popup.js") + (TEMPLATES / "map.js").read_text(encoding="utf-8"),
            "__BODY__": markup, "__SETTINGS__": data}
    parts = re.split("(" + "|".join(fill) + ")", (TEMPLATES / "index.html").read_text(encoding="utf-8"))
    return "".join(fill.get(part, part) for part in parts)       # one pass: nothing filled in is scanned for placeholders again


def build(feats: dict, bfeats: dict, search: dict, registry: list[dict], render: dict, initial: list[str], provenance_line: str) -> Path:
    """Writes the site into build/output/maplibre/ (rewritten completely) and returns it. Run after write_data and write_stats: it copies their files."""
    site = config.OUTPUT / SITE_DIR
    tiles.require_tools()
    shutil.rmtree(site, ignore_errors=True)
    site.mkdir(parents=True)
    archive = tiles.build(feats, bfeats, render["palette"], site / "tiles")
    shutil.copytree(VENDOR, site / "assets" / "vendor")
    shutil.copytree(map_page.DESIGN / "fonts", site / "assets" / "fonts")
    shutil.copytree(config.OUTPUT / "data" / "lookup", site / "data" / "lookup")
    shutil.copytree(config.OUTPUT / "data" / "stats", site / "data" / "stats")
    search_address = search_files(search, site / "data")
    prov = config.OUTPUT / "PROVENANCE.json"
    if prov.exists():
        shutil.copy(prov, site / "PROVENANCE.json")
    (site / "index.html").write_text(page(registry, render, initial, f"tiles/{tiles.versioned(archive)}", archive.stat().st_size, search_address, provenance_line), encoding="utf-8")
    return site
