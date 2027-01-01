"""End to end on the golden fixture (tests/fixture: 84 streets in 3 gemeenten, a canned Wikidata cache, the matching override layers; no network,
no real knowledge repository): reconcile must reproduce expected_final.json, and the downstream steps must run.
Run with: .venv/bin/python tests/test_e2e.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixture"


def run(script, env):
    r = subprocess.run([sys.executable, str(ROOT / "src" / script)], cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 0, f"{script} failed:\n{r.stdout[-800:]}\n{r.stderr[-1500:]}"


# build_map.py whole; where tippecanoe or pmtiles is missing (CI), only the tile archive is a stand-in
NO_TILE_TOOLS = """
import sys
sys.path.insert(0, "src")
import tiles
def build(feats, bfeats, palette, to_dir):
    to_dir.mkdir(parents=True)
    (to_dir / tiles.ARCHIVE).write_bytes(b"not a real archive")
    return to_dir / tiles.ARCHIVE
tiles.require_tools, tiles.build = (lambda: None), build
import build_map
build_map.main()
"""


def build_map(env):
    if shutil.which("tippecanoe") and shutil.which("pmtiles"):
        return run("build_map.py", env)
    r = subprocess.run([sys.executable, "-c", NO_TILE_TOOLS], cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 0, f"build_map.py failed:\n{r.stdout[-800:]}\n{r.stderr[-1500:]}"


def test_reconcile_reproduces_the_golden_classification_and_outputs_build():
    with tempfile.TemporaryDirectory() as d:
        build = Path(d) / "build"
        shutil.copytree(FIX / "build", build)
        env = {**os.environ, "STREETS_BUILD_DIR": str(build), "STREETS_KNOWLEDGE_DIR": str(FIX / "knowledge"), "WIKIDATA_CONTACT": ""}
        run("reconcile.py", env)
        got = {(r["gemeente_code"], r["street"]): r for r in json.loads((build / "enriched" / "streets_final.json").read_text())}
        expected = json.loads((FIX / "expected_final.json").read_text())
        assert len(got) == len(expected) == 84, (len(got), len(expected))
        bad = [(e["gemeente"], e["street"], {k: (e[k], got[(e["gemeente_code"], e["street"])].get(k)) for k in e if e[k] != got[(e["gemeente_code"], e["street"])].get(k)})
               for e in expected if any(e[k] != got[(e["gemeente_code"], e["street"])].get(k) for k in e)]
        assert not bad, f"{len(bad)} streets differ from the golden file, e.g. {bad[:3]}"
        for script in ("analyze.py", "export_csv.py"):
            run(script, env)
        build_map(env)
        assert (build / "output" / "streets_classified.csv").exists() and (build / "output" / "maplibre" / "index.html").exists()
        # the lists the website's contribution form reads: every gemeente, and each one's streets
        lookup = build / "output" / "data" / "lookup" / "v1"
        listed = json.loads((lookup / "gemeenten.json").read_text())["gemeenten"]
        assert {x["id"] for x in listed} == {g.lower() for g in {k[0] for k in got}} and len(listed) == 3, listed
        for x in listed:
            streets_of = {k[1] for k in got if k[0].lower() == x["id"]}
            assert set(json.loads((lookup / "streets" / f"{x['id']}.json").read_text())["streets"]) == streets_of, x["id"]
        # the counts the website's statistics pages read: every street, at its tier, dated like the build
        stats = json.loads((build / "output" / "data" / "stats" / "v1" / "gemeenten.json").read_text())
        for x in stats["gemeenten"]:
            tiers = [r["evidence_tier"] for k, r in got.items() if k[0].lower() == x["id"]]
            assert [sum(c) for c in zip(*x["tiers"].values())] == [tiers.count(t) for t in range(1, 6)], x["id"]
        assert len(stats["gemeenten"]) == 3
        for x in stats["gemeenten"]:
            described = sum(1 for k, r in got.items() if k[0].lower() == x["id"] and r["evidence_tier"] in (1, 2) and r.get("entity_description"))
            assert x["texts"]["street_descriptions"]["en"] == described, (x["id"], x["texts"], described)
        assert sum(x["texts"]["buurt_themes"]["en"] for x in stats["gemeenten"]) > 0
        assert (build / "output" / "maplibre" / "data" / "stats" / "v1" / "gemeenten.json").exists()
        prov = json.loads((build / "output" / "PROVENANCE.json").read_text())
        assert stats["generated_at"] == prov["generated_at"]
        assert {"generated_at", "code", "knowledge", "osm_snapshots"} <= prov.keys()


if __name__ == "__main__":
    fails = 0
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for n, f in tests:
        try:
            f(); print("ok  ", n)
        except Exception:
            fails += 1; print("FAIL", n); traceback.print_exc()
    print(f"{len(tests) - fails}/{len(tests)} end-to-end tests pass")
    sys.exit(1 if fails else 0)
