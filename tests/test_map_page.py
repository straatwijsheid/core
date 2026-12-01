"""Run with: .venv/bin/python tests/test_map_page.py"""
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import map_page

registry = [{"id": "gm0772", "name": "Eindhoven", "streets": 2965, "bounds": [[51.4, 5.4], [51.5, 5.5]]},
            {"id": "gm0861", "name": "Veldhoven", "streets": 784, "bounds": [[51.3, 5.3], [51.4, 5.4]], "rv": "x/REVIEW.md"}]
render = {"palette": ["#111111"], "basis": {}, "tiers": {}, "gray": {}, "unresolved": "u", "sheetBase": "s", "formUrl": "https://example.org/meedoen/"}
panel = map_page.gemeente_panel(registry, "map_x", render, ["gm0772"])
pages = {"panel": panel, "legend": map_page.legend(), "footer": map_page.footer("Built today.")}
for name, html in pages.items():
    assert not re.findall(r"__[A-Z_]+__", html), (name, re.findall(r"__[A-Z_]+__", html))      # every placeholder filled
style = map_page.style()
assert "--sw-brand:" in style and "url('assets/fonts/overpass-bold.woff2')" in style and "url('fonts/" not in style and "#gm-panel" in style
for weight in ("regular", "semibold", "bold", "extrabold"):
    assert (map_page.DESIGN / "fonts" / f"overpass-{weight}.woff2").exists(), weight
assert 'href="https://straatwijsheid.nl/"' in panel and "window[\"map_x\"]" in panel and "function buildBuurten" in panel
assert panel.count('class="gm-check"') >= 2 and 'data-g="gm0772" checked' in panel and 'data-g="gm0861" checked' not in panel
# the compact layout: the list, layers and legend are closed until asked for; every button that opens one has a target
for ident in ("gm-list", "ly-box", "sw-tap"):
    assert re.search(rf'<div id="{ident}"[^>]*\shidden>', panel), ident
assert re.search(r'<div id="legend-box"[^>]*\shidden>', pages["legend"])
for target in re.findall(r'data-panel="([a-z-]+)" aria-expanded', panel):
    assert f'id="{target}"' in panel + pages["legend"], target
assert "All 2 gemeenten" in panel and '"streets": 784' in panel          # the tap card names the number of streets
# the popup's route to the contribution form: the street and its gemeente are put in the link, every street knows its gemeente, and the tooltip has no link
assert '"formUrl":"https://example.org/meedoen/"' in panel and "sw-fix" in panel and "gemeente_name=" in panel and "&street=" in panel and "#sw-form" in panel
assert "f.properties.g = g.id" in panel and "if (f.properties.a !== undefined) f.properties.g" not in panel
assert 'params.get("embed")' in panel and 'params.get("g")' in panel
assert 'id="sw-credits"' in pages["legend"] and 'id="sw-key"' in pages["legend"]
assert "Local landmarks" in pages["legend"] and map_page.TAGLINE in pages["legend"]
assert "Built today." in pages["footer"]
print("ok")
