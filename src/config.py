"""Where things live and how this machine is set up: one place for every path and setting.

Lookup order for each setting: environment variable > `config.local.toml` in the repository root (git-ignored, machine-specific, may hold
personal details such as the Wikidata contact) > default. `config.example.toml` documents the keys.

  setting            env variable            config.local.toml key   default
  build directory    STREETS_BUILD_DIR       build_dir               <repo>/build   (git-ignored; raw/ enriched/ output/ cache/ names/, everything rebuildable)
  knowledge dir      STREETS_KNOWLEDGE_DIR   knowledge_dir           <repo>/knowledge   (the knowledge repository checked out; `pipeline.py bootstrap` clones it)
  knowledge repo     STREETS_KNOWLEDGE_REPO  knowledge_repo          https://github.com/straatwijsheid/knowledge.git
  Wikidata contact   WIKIDATA_CONTACT        wikidata_contact        (none: lookups work but are throttled harder)
  blob container     STREETS_BLOB_SAS_URL    blob_sas_url            (none; the Azure Storage container SAS URL for remote_lookup.py hand-offs. A secret)
  Overpass URL       OVERPASS_URL            overpass_url            https://overpass-api.de/api/interpreter
  OSM source         OSM_SOURCE              osm_source              extract    (streets, etymology and places from the Geofabrik extract scanned by osm_extract.py; `overpass` queries Overpass instead)
  OSM extract dir    OSM_EXTRACT_DIR         osm_extract_dir         <build>/raw/extract
  help/guide page    GUIDE_URL               guide_url               https://straatwijsheid.nl/meedoen/   (linked from the map and from every review sheet)
  map opens on       MAP_DEFAULT_GEMEENTE    map_default_gemeente    Eindhoven   (a gemeente name or CBS code; if unknown, all are shown)
  map renderer       MAP_RENDERER            map_renderer            maplibre  (the tiled map, output/maplibre/, needs tippecanoe and pmtiles; "leaflet" builds only the old page, until it is removed)
  basemap tile URL   TILE_URL                tile_url                https://tile.openstreetmap.org/{z}/{x}/{y}.png   (TILE_ATTRIBUTION / tile_attribution: the credit the provider requires)

Rebuildable data lives under the build directory: raw/ enriched/ output/ cache/ names/. `python src/config.py` prints the resolved settings (the contact is only shown as set / not set).
"""
from __future__ import annotations

import os
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCAL_FILE = ROOT / "config.local.toml"


def _local() -> dict:
    try:
        return tomllib.loads(LOCAL_FILE.read_text())
    except FileNotFoundError:
        return {}


_LOCAL = _local()


def setting(env: str, key: str, default=None):
    """environment variable > config.local.toml > default; empty values count as unset."""
    v = os.environ.get(env) or _LOCAL.get(key)
    return v if v not in (None, "") else default


def _dir(value) -> Path | None:
    return Path(value).expanduser().resolve() if value else None


BUILD_DIR = _dir(setting("STREETS_BUILD_DIR", "build_dir")) or ROOT / "build"
KNOWLEDGE = _dir(setting("STREETS_KNOWLEDGE_DIR", "knowledge_dir")) or ROOT / "knowledge"
KNOWLEDGE_REPO = setting("STREETS_KNOWLEDGE_REPO", "knowledge_repo", "https://github.com/straatwijsheid/knowledge.git")
GLOBAL = KNOWLEDGE / "global"        # curated lists that apply everywhere; per-gemeente knowledge is under KNOWLEDGE/gemeenten (see knowledge.py)
CONTACT = setting("WIKIDATA_CONTACT", "wikidata_contact")
OVERPASS_URL = setting("OVERPASS_URL", "overpass_url", "https://overpass-api.de/api/interpreter")
# The map's basemap. The OpenStreetMap tile policy asks sites not to hard-code the tile URL, so switching provider is a setting, not a code change.
# One stable address for "how do I help": the Take part page on the website (it links to the review guide and, without GitHub, the form).
GUIDE_URL = setting("GUIDE_URL", "guide_url", "https://straatwijsheid.nl/meedoen/")
MAP_DEFAULT_GEMEENTE = setting("MAP_DEFAULT_GEMEENTE", "map_default_gemeente", "Eindhoven")   # switched on when the map opens
MAP_RENDERER = setting("MAP_RENDERER", "map_renderer", "maplibre")            # the tiled map (core#45); "leaflet" is the old page, kept until it is removed
if MAP_RENDERER not in ("leaflet", "maplibre"):
    raise ValueError(f'map_renderer must be "leaflet" or "maplibre", not {MAP_RENDERER!r}')
TILE_URL = setting("TILE_URL", "tile_url", "https://tile.openstreetmap.org/{z}/{x}/{y}.png")
TILE_ATTRIBUTION = setting("TILE_ATTRIBUTION", "tile_attribution", '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors')

RAW, ENRICHED, OUTPUT, CACHE, NAMES = (BUILD_DIR / d for d in ("raw", "enriched", "output", "cache", "names"))
OSM_SOURCE = setting("OSM_SOURCE", "osm_source", "extract")        # "extract" (a Geofabrik .osm.pbf scanned by osm_extract.py, refreshed by osm_refresh.py) or "overpass" (queries)
OSM_EXTRACT_DIR = _dir(setting("OSM_EXTRACT_DIR", "osm_extract_dir")) or RAW / "extract"
if OSM_SOURCE not in ("overpass", "extract"):
    raise SystemExit(f"osm_source must be 'overpass' or 'extract', not {OSM_SOURCE!r}")


def rel(path) -> str:
    """A path for messages: relative to the repository when inside it, absolute otherwise (the build directory may be elsewhere)."""
    p = Path(path)
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def ensure_dirs() -> None:
    """Create the build directories (scripts that write call this; reading scripts do not)."""
    for d in (RAW, ENRICHED, OUTPUT, CACHE, NAMES):
        d.mkdir(parents=True, exist_ok=True)


def describe() -> str:
    rows = [("repository", ROOT), ("build directory", BUILD_DIR), ("raw", RAW), ("enriched", ENRICHED), ("output", OUTPUT),
            ("cache", CACHE), ("names", NAMES), ("knowledge", KNOWLEDGE), ("knowledge repo", KNOWLEDGE_REPO), ("wikidata contact", "set" if CONTACT else "not set"), ("overpass", OVERPASS_URL), ("tiles", TILE_URL),
            ("local config", LOCAL_FILE if LOCAL_FILE.exists() else f"{LOCAL_FILE.name} not present")]
    return "\n".join(f"{k:18}{v}" for k, v in rows)


ensure_dirs()      # the build directory is created on first use


if __name__ == "__main__":
    print(describe())
