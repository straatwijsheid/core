"""Run with: .venv/bin/python tests/test_remote_lookup.py   (no build or network needed)

The hand-off: export names -> run the lookups elsewhere (retrying dropped connections) -> merge into build/enriched -> the normal
resumable lookup finds every name already cached."""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
tmp = tempfile.TemporaryDirectory()
os.environ["STREETS_BUILD_DIR"] = tmp.name
os.environ["WIKIDATA_CONTACT"] = "test-only"
import requests
import config
import enrich_wikidata as W
import remote_lookup as R

# retrying: a dropped connection is retried with backoff; a name that never works comes back None (and is left out of the cache)
calls, waits = [], []
def flaky():
    calls.append(1)
    if len(calls) < 3:
        raise requests.ConnectionError("dropped")
    return "ok"
assert R.retrying(flaky, "x", sleep=waits.append) == "ok" and waits == [5.0, 10.0], waits
assert R.retrying(lambda: (_ for _ in ()).throw(requests.Timeout()), "x", attempts=2, sleep=waits.append) is None

# export (streets named directly: the geopandas read is replaced) -> run -> merge
names = [f"Teststraat {i}" for i in range(30)] + ["Cachedlaan"]
config.ENRICHED.mkdir(parents=True, exist_ok=True)
cache = config.ENRICHED / "all_streets_wikidata.jsonl"
cache.write_text(json.dumps({"street": "Cachedlaan", "category": "x"}) + "\n")
W.missing_street_names = lambda cache_path, gem=None: sorted(n for n in names if n not in R.read_keys(cache_path, "street"))
assert R.main(["export", "job1"]) == 0
job = R.job_dir("job1")
assert len(R.read_names(job / "in" / "streets.txt")) == 30

attempts = {}
def lookup(name):                                            # Teststraat 3 drops once; Teststraat 7 never works
    attempts[name] = attempts.get(name, 0) + 1
    if name == "Teststraat 7" or (name == "Teststraat 3" and attempts[name] == 1):
        raise requests.ConnectionError("dropped")
    return {"street": name, "category": "person"}
W.lookup_street = lookup
R.time.sleep = lambda s: None
assert R.main(["run", "job1", "--workers", "2"]) == 0
done = R.read_keys(job / "out" / "all_streets_wikidata.jsonl", "street")
assert len(done) == 29 and "Teststraat 7" not in done and "Teststraat 3" in done

# an interrupted run resumes: nothing is looked up twice
attempts.clear()
assert R.main(["run", "job1"]) == 0
assert attempts == {"Teststraat 7": attempts["Teststraat 7"]}, attempts

# merge: new names added once, failed rows skipped, a second merge adds nothing
(job / "out" / "all_streets_wikidata.jsonl").open("a").write(json.dumps({"street": "Kapot", "category": "error"}) + "\n")
assert R.merge_file(job / "out" / "all_streets_wikidata.jsonl", cache, "street") == (29, 0, 1)
assert R.merge_file(job / "out" / "all_streets_wikidata.jsonl", cache, "street") == (0, 29, 1)

# the normal pipeline now sees them as cached: only the failed name is still missing
assert W.missing_street_names(cache) == ["Teststraat 7"]
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()) as out:
    W.lookup_all_resumable(names, cache, workers=1, delay=0, lookup=lambda n: None)
assert "Resuming: 30/31 already cached" in out.getvalue(), out.getvalue()

# candidates: same shape as the normal file, merged by "core"
import wikidata_candidates as C
C.fetch_rows = lambda ns: [{"core": n, "lang": "nl", "hits": []} for n in ns]
(job / "in" / "candidates.txt").write_text("Alpha\nBeta\n")
assert R.main(["run", "job1"]) == 0
cands = config.ENRICHED / "wikidata_candidates.jsonl"
assert R.merge_file(job / "out" / "wikidata_candidates.jsonl", cands, "core") == (2, 0, 0)

# the blob URL keeps the SAS query and quotes the name
os.environ["STREETS_BLOB_SAS_URL"] = "https://acct.blob.core.windows.net/box?sv=1&sig=abc"
R.config._LOCAL = {}
assert R.blob_url("jobs/job1/in/streets.txt") == "https://acct.blob.core.windows.net/box/jobs/job1/in/streets.txt?sv=1&sig=abc"
print("ok")
