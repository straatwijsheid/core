"""Run with: .venv/bin/python tests/test_lookup_progress.py   (no build or network needed)"""
import contextlib
import io
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import enrich_wikidata as E

now = time.mktime((2026, 12, 12, 11, 0, 0, 0, 0, -1))
line = E.progress_line(300, 1200, 180, now)                  # 300 names in 3 min: 100 a minute, 900 left
assert "300/1,200 new names (25%)" in line and "100 names/min" in line and "ETA 11:09 (9 min left)" in line, line
assert "rate not known yet" in E.progress_line(0, 10, 0, now)
assert "(100%)  done in 2 min" in E.progress_line(10, 10, 120, now)

# A run reports while it goes and at the end, and only for names not already cached.
E._safe_lookup = lambda name: {"street": name, "category": "unresolved"}
with tempfile.TemporaryDirectory() as d:
    cache = Path(d) / "cache.jsonl"
    cache.write_text(json.dumps({"street": "a"}) + "\n")
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        E.lookup_all_resumable(["a", "b", "c"], cache, workers=1, delay=0, every=0)
    text = out.getvalue()
    assert "Looking up 2 new names" in text and "1/2 new names (50%)" in text and "2/2 new names (100%)" in text, text
    assert len(cache.read_text().splitlines()) == 3
print("ok")
