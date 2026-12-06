"""OpenStreetMap extracts must never reach git, wherever they are put (the build directory is configurable)."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def ignored(repo, path):
    return subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", path]).returncode == 0


def test_extracts_are_ignored_in_core_at_any_depth():
    for p in ("netherlands-latest.osm.pbf", "src/x.osm.pbf", "docs/a/b/noord-brabant.pbf", "build/raw/extract/streets.jsonl.gz", "extract/places.json"):
        assert ignored(ROOT, p), p


def test_extracts_are_ignored_in_knowledge_too():
    kn = ROOT / "knowledge"
    if not (kn / ".git").exists():
        return
    for p in ("netherlands-latest.osm.pbf", "global/x.pbf", "gemeenten/a/b/x.osm.pbf"):
        assert ignored(kn, p), p


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
    print("ok")
