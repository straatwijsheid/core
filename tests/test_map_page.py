"""Run with: .venv/bin/python tests/test_map_page.py"""
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import map_data
import map_gl
import map_page
import provenance

registry = [{"id": "gm0772", "name": "Eindhoven", "streets": 2965, "bounds": [[51.4, 5.4], [51.5, 5.5]]},
            {"id": "gm0861", "name": "Veldhoven", "streets": 784, "bounds": [[51.3, 5.3], [51.4, 5.4]], "rv": "x/REVIEW.md"}]
render = {"basis": {}, "tiers": {}, "unresolved": "u", "sheetBase": "s", "formUrl": "https://example.org/meedoen/"}
panel = map_page.panel_markup(registry, ["gm0772"])
parts = {"panel": panel, "legend": map_page.legend(), "footer": map_page.footer("Built today.")}
for name, html in parts.items():
    assert not re.findall(r"__[A-Z_]+__", html), (name, re.findall(r"__[A-Z_]+__", html))      # every placeholder filled
page = map_gl.page(registry, render, ["gm0772"], "tiles/map.pmtiles?v=a", 1, "data/search.json?v=b", "Built today.")
assert "--sw-brand:" in page and "url('assets/fonts/overpass-bold.woff2')" in page and "url('fonts/" not in page and "#gm-panel" in page
for weight in ("regular", "semibold", "bold", "extrabold"):
    assert (map_page.DESIGN / "fonts" / f"overpass-{weight}.woff2").exists(), weight
assert 'href="https://straatwijsheid.nl/"' in panel
assert panel.count('class="gm-check"') >= 2 and 'data-g="gm0772" checked' in panel and 'data-g="gm0861" checked' not in panel
# the compact layout: the list, layers and legend are closed until asked for; every button that opens one has a target
for ident in ("gm-list", "ly-box", "sw-tap"):
    assert re.search(rf'<div id="{ident}"[^>]*\shidden>', panel), ident
assert re.search(r'<div id="legend-box"[^>]*\shidden>', parts["legend"])
for target in re.findall(r'data-panel="([a-z-]+)" aria-expanded', panel):
    assert f'id="{target}"' in panel + parts["legend"], target
assert "All 2 gemeenten" in panel and '"streets":784' in page          # the tap card names the number of streets
# the popup's route to the contribution form: the street and its gemeente are put in the link
assert '"formUrl":"https://example.org/meedoen/"' in page and "sw-fix" in page and "gemeente_name=" in page and "&street=" in page and "#sw-form" in page
# the address options
assert 'params.get("embed")' in page and 'params.get("g")' in page
assert 'id="sw-credits"' in parts["legend"] and 'id="sw-key"' in parts["legend"]
assert "Local landmarks" in parts["legend"] and map_page.TAGLINE in parts["legend"]
assert "Built today." in parts["footer"]
# a gemeente's own data is credited by the page, from the registry, in the place the provenance line keeps for it
line = provenance.line({"generated_at": "2027-01-01T00:00:00Z", "code": {"commit": "a", "dirty": False},
                        "knowledge": {"commit": "b", "dirty": False}, "osm_snapshots": {}})
assert "Rotterdam" not in line and provenance.GEMEENTE_SLOT in line
credited = map_gl.page([{**registry[0], "cr": "Gemeente X"}], render, ["gm0772"], "tiles/map.pmtiles?v=a", 1, "data/search.json?v=b", line)
assert '<span class="sw-gm-credit"></span>, Wikidata' in credited and provenance.GEMEENTE_SLOT not in credited
assert '"cr":"Gemeente X"' in credited and "All sources" in credited
assert map_data.credits_for({"GM0599": {"gemeente_data", "wikidata"}, "GM0772": {"wikidata"}}) == {"GM0599": map_data.GEMEENTE_CREDITS["GM0599"]}
try:
    map_data.credits_for({"GM0772": {"gemeente_data"}})
except SystemExit as e:
    assert "GM0772" in str(e)
else:
    raise AssertionError("gemeente data without a credit must stop the build")
print("ok")
