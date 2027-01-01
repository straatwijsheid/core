"""Run with: .venv/bin/python tests/test_popup_reason.py"""
import json
import shutil
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import map_data
import map_gl
import map_page
import overrides

# only a reviewer's reason reaches the map; the pipeline's own notes do not
assert map_data.reason({"notes": overrides.CORRECTION_NOTE + "No mine there"}) == "No mine there"
for note in ("kept as-is; theme present but not strong enough", "derived by the titles rule", None, float("nan")):
    assert map_data.reason({"notes": note}) is None, note

if not shutil.which("node"):
    print("ok (node not found: popup text not checked)")
    sys.exit(0)
words = map_gl.strings({"tiers": {"2": "t2", "4": "t4"}, "basis": {}, "unresolved": "u"})
script = map_page.template("i18n.js") + map_page.template("popup.js") + f"\nvar I = swI18n({json.dumps(words)}, 'en');" + """
var t = swPopup([], {sheetBase: "s", formUrl: "f"}, I).tpl;
var r = "See <b> (https://example.org/a.pdf): taken";
var named = {properties: {n: "A", g: "gm1", e: "X", c: "place", s: "", t: 2, b: "claude_knowledge", r: r}};
var unnamed = {properties: {n: "B", g: "gm1", t: 4, c: "unresolved", r: r}};
console.log(JSON.stringify([t(named), t(named, true), t(unnamed), t({properties: {n: "C", g: "gm1", t: 4, c: "thing"}})]));
"""
click, hover, unnamed, without = json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)
link = "<a href='https://example.org/a.pdf' target='_blank' rel='noopener'>https://example.org/a.pdf</a>"
for html in (click, unnamed):
    assert "<b>Why:</b> See &lt;b&gt; (" + link + "): taken" in html, html
assert "Why:" not in hover and "Why:" not in without
print("ok")
