"""The map's string table (core#140): every key in every language, every key the page asks for, and the English in the markup the same as
the table's. Run with: .venv/bin/python tests/test_map_strings.py"""
import json
import re
import shutil
import subprocess
import sys
from html import unescape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import localized
import map_gl
import map_page
from map_style import RULE_BASIS, SOURCE_LABELS
from tiers import TIER_NAMES

render = {"tiers": {str(k): v for k, v in TIER_NAMES.items()}, "basis": {**SOURCE_LABELS, **RULE_BASIS}, "unresolved": "u"}
words = map_gl.strings(render)
for key, row in words.items():
    # a category or finer type is shown in English as its own value
    wanted = {"nl", "fy"} if key.startswith(("cat.", "subcat.")) else set(localized.LANGUAGES)
    assert set(row) == wanted and all(row.values()), (key, row)
    holes = [sorted(re.findall(r"\{\w+\}", text)) for text in row.values()]
    assert all(h == holes[0] for h in holes), (key, holes)

i18n = map_page.template("i18n.js")
assert json.loads(re.search(r"SW_LANGS = (\[.*?\])", i18n).group(1)) == list(localized.LANGUAGES)

# the keys the markup and the scripts name
markup = map_page.panel_markup([{"id": "gm0772", "name": "Eindhoven", "streets": 2965}], []) + map_page.legend() + (map_gl.TEMPLATES / "index.html").read_text()
asked = set(re.findall(r'data-i18n="([^"]+)"', markup)) | {pair.split(":")[1] for a in re.findall(r'data-i18n-attr="([^"]+)"', markup) for pair in a.split(",")}
scripts = map_page.template("popup.js") + (map_gl.TEMPLATES / "map.js").read_text()
asked |= set(re.findall(r'"((?:popup|map|error|search|way|buurt|chips|tap|legend|level)\.[A-Za-z]+)"', scripts))
assert not {unescape(k) for k in asked} - set(words), {unescape(k) for k in asked} - set(words)

# the page is written in English before the script runs: the same words as the table's
for key, n, text in re.findall(r'data-i18n="([^"]+)"(?: data-n="(\d+)")?[^>]*>([^<]*)<', markup):
    want = words[unescape(key)]["en"].replace("{n}", f"{int(n):,}" if n else "{n}")
    assert unescape(text) in (want, want.replace("{n}", n)), (key, text, want)

if shutil.which("node"):
    probe = i18n + ('console.log(JSON.stringify([swLanguage("fy", "nl", ["en"]), swLanguage(null, "nl", ["fy"]), swLanguage("de", null, ["de-DE", "fy-NL", "nl"]),'
                    ' swLanguage(null, null, ["nl-NL", "en"]), swLanguage(null, null, ["de"]), swLanguage(null, null, undefined)]));')
    got = json.loads(subprocess.run(["node", "-e", probe], check=True, capture_output=True, text=True).stdout)
    assert got == ["fy", "nl", "fy", "nl", "en", "en"], got
print("ok")
