"""Plant and animal names: turn a generic 'Plant'/'Bird' description into the actual species.

knowledge/global/species.txt          Dutch stem = English name | Latin name   (matched with suffix stripping)
knowledge/global/species_streets.txt  Street name = English | Latin | Dutch stem (exact, for names the stems miss)
Description format: "<Latin>; Dutch name '<stem>'" (kept stable: other rules and the tooltip depend on it)."""
from __future__ import annotations

import re
from functools import lru_cache

from .base import GLOBAL, core, read_lines

# placeholders / obscure local names that must never get a species from the stem dictionary
SKIP = set("fliere knelisroos kriezel krullevaar lieverman melkster repeltand roskam hennegras leliegras kropaar kwikzeel lichtmot "
           "stippelmot satijnvlinder wapendrager waardjes roomvlek drietand hondsklauw batspade bonkspade mignon zilverdas kuikenvlaas "
           "kattevlaas avondrood aurelia zilveren maan mol".split())   # "mol" would match Molenstraat (mill) as a mole
SUFFIX = ["hol", "rand", "nest", "vlucht", "slag", "ekker", "graaf", "veld", "laantje", "beemden", "beemd", "haag", "hage", "donk", "laar",
          "laan", "lanen", "gang", "wissel", "spoor", "hof", "ven", "dijkje", "dijk", "boom", "bos", "akkers", "akker", "gaarde", "aar",
          "je", "tje", "s", "en", "e", "n"]
EXTRA_SUFFIX = ["horst", "burcht", "kuil", "kamp", "rode", "rijs", "berg", "beek", "singel", "pad", "weg", "plein", "erf", "dreef", "tuin",
                "kwartier", "weide", "weidenstraat", "land", "straat", "steeg", "hoek", "hoeve", "gors", "bult", "wei", "blok", "kolk", "poel",
                "kom", "gracht", "vaart", "lei", "dries", "wal", "kade", "stede", "plantsoen", "park", "veen", "moer", "mussen", "vogel",
                "vlinder", "blauwtje", "page", "spoor", "en", "er"]
GENERIC_DESCRIPTIONS = {None, "Vegetable or crop", "Animal", "Mammal or animal", "Flower", "Bird", "Mammal", "Plant", "Plant or tree",
                        "Tree or plant", "Herb", "Crop or fruit", "Crop", "Fruit", "Wild plant", "Bird or animal", "Fish", "Fish or bird",
                        "Tree or shrub", "Tree", "Wildflower", "Grass or plant", "Wild or water plant", "Tree, shrub or plant", "Butterfly",
                        "Grain crop", "Apple variety", "Herb or spice", "Flowering plant genus", "Flowering shrub genus",
                        "Silver-prefixed plant", "Bird or fish", "Shellfish or crab"}


@lru_cache(None)
def stems() -> dict:
    out = {}
    for line in read_lines(GLOBAL / "species.txt"):
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        en, la = v.split("|", 1)
        if k.lower() in SKIP or en.startswith("Wild plant (") or "moorland name" in en or "(butterfly name)" in en:
            continue
        out[k.lower()] = (en, la)
    return out


@lru_cache(None)
def streets() -> dict:
    out = {}
    for line in read_lines(GLOBAL / "species_streets.txt"):
        if "=" in line:
            s, v = line.split("=", 1)
            en, la, stem = v.split("|")
            out[s] = (en, la, stem)
    return out


def _find(label: str, suffixes) -> str | None:
    seen = set()

    def rec(x, d=0):
        if x in stems():
            return x
        if d > 3 or x in seen:
            return None
        seen.add(x)
        for s in suffixes:
            if x.endswith(s) and len(x) - len(s) >= 3:
                r = rec(x[:-len(s)], d + 1)
                if r:
                    return r
        return None

    return rec(label.lower().strip())


def _strip_article(s):
    return re.sub(r"^(de|het|'t|den|De|Het|Den)\s+", "", s).strip()


def find_stem(street: str) -> str | None:
    """The dictionary stem a street name denotes, or None. Tries the name, then with progressively
    more road/habitat words removed."""
    base = _strip_article(street).lower()
    cands = [base, _strip_article(core(street)).lower()]
    for c in list(cands):
        for s in EXTRA_SUFFIX:
            if c.endswith(s) and len(c) - len(s) >= 3:
                cands.append(c[:-len(s)])
    for c in cands:
        k = _find(c, SUFFIX)
        if k:
            return k
    return None


def describe(street: str) -> tuple[str, str, str] | None:
    """(English name, Latin name, Dutch stem) for a plant/animal street, or None."""
    if street in streets():
        return streets()[street]
    k = find_stem(street)
    if k:
        en, la = stems()[k]
        return en, la, k
    return None


def description(latin: str, stem: str) -> str:
    return f"{latin}; Dutch name '{stem}'"


# the short kind-of-living-thing descriptions (mostly Wikidata's) that many plant and animal namesakes share
DUTCH_KINDS = {
    "genus of plants": "plantengeslacht", "genus of flowering plants": "geslacht van bloeiende planten",
    "genus of flowering plants in the rose family Rosaceae": "plantengeslacht uit de rozenfamilie (Rosaceae)",
    "genus of birds": "vogelgeslacht", "genus of mammals": "geslacht van zoogdieren", "genus of insects": "insectengeslacht",
    "genus of plants in the conifer family Pinaceae": "coniferengeslacht uit de dennenfamilie (Pinaceae)",
    "genus of evergreen, coniferous tree": "geslacht van groenblijvende naaldbomen", "species of bird": "vogelsoort",
    "species of plant": "plantensoort", "species of insect": "insectensoort", "species of mammal": "zoogdiersoort",
    "species of butterfly": "vlindersoort", "species of thrush": "lijstersoort", "species of mollusc": "weekdiersoort",
    "species of fish": "vissoort", "species of beech tree": "beukensoort", "species of fruit tree": "soort fruitboom",
    "species of flowering plant": "soort bloeiende plant", "species of small passerine bird": "kleine zangvogelsoort",
    "species of mustelid (Mustelidae)": "soort marterachtige (Mustelidae)", "family of birds": "vogelfamilie",
    "family of insects": "insectenfamilie", "family of the order passerine birds": "familie van zangvogels",
    "subfamily of birds": "onderfamilie van vogels", "plant of the pea family": "plant uit de vlinderbloemenfamilie",
    "plant of the daisy family": "plant uit de composietenfamilie", "plant of the mustard family": "plant uit de kruisbloemenfamilie",
    "plant of the rose family": "plant uit de rozenfamilie", "plant of the mint family": "plant uit de lipbloemenfamilie",
    "popular deciduous tree": "veel voorkomende loofboom", "fruit of the cherry tree": "vrucht van de kersenboom",
    "large carnivorous bird": "grote roofvogel", "songbird": "zangvogel", "seabird": "zeevogel", "climbing plant": "klimplant",
    "thorny shrub": "doornstruik", "shrub": "struik", "tree": "boom", "fern": "varen", "grass": "gras", "moss": "mos", "insect": "insect",
    "Bird": "vogel", "Animal": "dier", "Plant": "plant", "plant": "plant", "Shellfish or crab": "schelpdier of krab",
    "Tree or plant": "boom of plant", "Plant or fruit variety": "plant of fruitras", "Tree, plant or fruit variety": "boom, plant of fruitras",
}


def dutch_description(english: str | None, name: str | None) -> str | None:
    """The Dutch for a plant or animal description, None for any other text. `name` is the namesake as the Dutch map shows it: the
    Dutch name in the description is left out where it only repeats that ("Berk - Betula", not "Berk - Betula; Nederlandse naam 'berk'")."""
    m = re.fullmatch(r"(.+); Dutch name '(.+)'", english or "")
    if not m:
        return DUTCH_KINDS.get(english or "")
    latin, stem = m.groups()
    return latin if stem.lower() == (name or "").lower() else f"{latin}; Nederlandse naam '{stem}'"
