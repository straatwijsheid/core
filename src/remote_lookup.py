"""Run the slow Wikidata lookups somewhere else (a Raspberry Pi, a small VM) and bring the results back.

The two stages that take hours (enrich_wikidata.py: street names; wikidata_candidates.py: candidate lists) only need a list of names and
the internet. This script splits them off:

  on the machine with the build directory (the Mac)
    python src/remote_lookup.py export JOB [--gemeente X ...] [--candidates] [--upload]
        writes <build>/remote/JOB/in/streets.txt (street names the cache has not looked up) and, with --candidates, candidates.txt
    python src/remote_lookup.py merge JOB [--download]
        appends the results to build/enriched/all_streets_wikidata.jsonl and wikidata_candidates.jsonl, skipping names already there and
        failed lookups, so the normal `pipeline.py add` and `wikidata_candidates.py` find them cached

  on the Pi (needs only requests, no geopandas, no build directory, no extract: see docs/pipeline.md)
    python src/remote_lookup.py run JOB [--download] [--sync-every MINUTES]
        runs the lookups with retry and backoff, appends to <build>/remote/JOB/out/*.jsonl, resumable (kill it, start it again)

  in between, either copy <build>/remote/JOB with rsync, or use an Azure Storage container (no extra package, only requests):
    STREETS_BLOB_SAS_URL (or blob_sas_url in config.local.toml) = the container's SAS URL, with read/write/list rights. A secret: never commit it.
    python src/remote_lookup.py upload JOB [in|out]      python src/remote_lookup.py download JOB [in|out]
  Blobs are named  jobs/JOB/in/<file>  and  jobs/JOB/out/<file>.

Only street names are sent to Wikidata, as in the normal run; a job holds nothing else. The Wikidata contact comes from WIKIDATA_CONTACT
or config.local.toml, never from a tracked file."""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote, urlsplit

import requests

import config
import enrich_wikidata as W

STREETS_RESULT, CANDIDATES_RESULT = "all_streets_wikidata.jsonl", "wikidata_candidates.jsonl"
FILES = {"in": ("streets.txt", "candidates.txt"), "out": (STREETS_RESULT, CANDIDATES_RESULT)}
CHUNK = 25
JOB_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def job_dir(job: str) -> Path:
    if not JOB_ID.match(job):
        raise SystemExit(f"job name {job!r}: use letters, digits, . _ - (at most 64)")
    return config.BUILD_DIR / "remote" / job


def read_names(path: Path) -> list[str]:
    return [l.strip() for l in path.read_text().splitlines() if l.strip()] if path.exists() else []


def read_keys(path: Path, key: str) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(l)[key] for l in path.read_text().splitlines() if l.strip()}


# ---- retry -----------------------------------------------------------------------------------------------------------------------

def retrying(fn, what: str, attempts: int = 8, first: float = 5.0, cap: float = 300.0, sleep=None):
    """fn() with exponential backoff on dropped connections, timeouts and HTTP errors; None after the last attempt (the caller leaves the
    name out of the results, so a later run tries it again)."""
    sleep = sleep or time.sleep
    for n in range(attempts):
        try:
            return fn()
        except (requests.RequestException, RuntimeError) as e:       # RuntimeError: wikidata_candidates.get() gave up on throttling
            wait = min(cap, first * 2 ** n)
            print(f"  {what}: {type(e).__name__} (attempt {n + 1}/{attempts}); {'waiting %.0f s' % wait if n + 1 < attempts else 'giving up for now'}", flush=True)
            if n + 1 < attempts:
                sleep(wait)
    return None


# ---- Azure Storage over its REST API (a container SAS URL; no SDK) ---------------------------------------------------------------

def blob_url(name: str) -> str:
    sas = config.setting("STREETS_BLOB_SAS_URL", "blob_sas_url")
    if not sas:
        raise SystemExit("no blob container: set STREETS_BLOB_SAS_URL (or blob_sas_url in config.local.toml) to the container's SAS URL")
    u = urlsplit(sas)
    return f"{u.scheme}://{u.netloc}{u.path.rstrip('/')}/{quote(name)}?{u.query}"


def blob_put(name: str, path: Path) -> bool:
    r = requests.put(blob_url(name), data=path.read_bytes(), timeout=300,
                     headers={"x-ms-blob-type": "BlockBlob", "x-ms-version": "2022-11-02", "Content-Type": "text/plain; charset=utf-8"})
    r.raise_for_status()
    return True


def blob_get(name: str, path: Path) -> bool:
    r = requests.get(blob_url(name), timeout=300, headers={"x-ms-version": "2022-11-02"})
    if r.status_code == 404:
        return False
    r.raise_for_status()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.with_suffix(path.suffix + ".part").write_bytes(r.content)
    path.with_suffix(path.suffix + ".part").replace(path)
    return True


def upload(job: str, side: str) -> None:
    for f in FILES[side]:
        p = job_dir(job) / side / f
        if p.exists():
            ok = retrying(lambda: blob_put(f"jobs/{job}/{side}/{f}", p), f"upload {f}")
            print(f"uploaded jobs/{job}/{side}/{f}" if ok else f"upload of {f} failed; it stays in {config.rel(p)}")


def download(job: str, side: str) -> None:
    for f in FILES[side]:
        got = blob_get(f"jobs/{job}/{side}/{f}", job_dir(job) / side / f)
        print(f"{'downloaded' if got else 'not in the container:'} jobs/{job}/{side}/{f}")


# ---- export (the machine with the build directory) -------------------------------------------------------------------------------

def cmd_export(a) -> int:
    d = job_dir(a.job) / "in"
    d.mkdir(parents=True, exist_ok=True)
    cache = config.ENRICHED / STREETS_RESULT
    streets = W.missing_street_names(cache, a.gemeente)
    (d / "streets.txt").write_text("".join(n + "\n" for n in streets))
    print(f"{len(streets):,} street names -> {config.rel(d / 'streets.txt')}")
    if a.candidates:
        import wikidata_candidates as C
        names = C.missing()
        (d / "candidates.txt").write_text("".join(n + "\n" for n in names))
        print(f"{len(names):,} names for candidate lists -> {config.rel(d / 'candidates.txt')}")
    if a.upload:
        upload(a.job, "in")
    return 0


# ---- run (the Pi) ----------------------------------------------------------------------------------------------------------------

def run_streets(names: list[str], out: Path, workers: int) -> None:
    W.lookup_all_resumable(names, out, workers=workers, lookup=lambda n: retrying(lambda: W.lookup_street(n), n))


def run_candidates(names: list[str], out: Path) -> None:
    import wikidata_candidates as C
    todo = [n for n in names if n not in read_keys(out, "core")]
    print(f"{len(todo):,} names for candidate lists ({len(names) - len(todo):,} already done)", flush=True)
    for start in range(0, len(todo), CHUNK):
        rows = retrying(lambda: C.fetch_rows(todo[start:start + CHUNK]), f"candidates {start}-{start + CHUNK}")
        if rows is None:
            continue                                             # left out; the next run tries it again
        with out.open("a") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{min(start + CHUNK, len(todo)):,} / {len(todo):,}", flush=True)


def cmd_run(a) -> int:
    if not config.CONTACT:
        raise SystemExit("set WIKIDATA_CONTACT (or wikidata_contact in config.local.toml) first: Wikidata throttles clients without one")
    base = job_dir(a.job)
    if a.download:
        download(a.job, "in")
    streets, candidates = read_names(base / "in" / "streets.txt"), read_names(base / "in" / "candidates.txt")
    if not streets and not candidates:
        raise SystemExit(f"nothing to do: no names in {base / 'in'} (run `export` on the other machine and copy or upload it)")
    out = base / "out"
    out.mkdir(parents=True, exist_ok=True)
    syncer = None
    if a.sync_every:
        import threading
        stop = threading.Event()
        def sync():
            while not stop.wait(a.sync_every * 60):
                upload(a.job, "out")
        syncer = threading.Thread(target=sync, daemon=True)
        syncer.start()
    try:
        if streets:
            run_streets(streets, out / STREETS_RESULT, a.workers)
        if candidates:
            run_candidates(candidates, out / CANDIDATES_RESULT)
    finally:
        if syncer:
            stop.set()
        if a.sync_every or a.upload:
            upload(a.job, "out")
    print("Done")
    return 0


# ---- merge (the machine with the build directory) --------------------------------------------------------------------------------

def merge_file(src: Path, dest: Path, key: str) -> tuple[int, int, int]:
    """Append the rows of src that dest does not have (by key). Failed lookups (category "error") are skipped so they are looked up again.
    Returns (added, already there, failed)."""
    have = read_keys(dest, key)
    add, dup, bad = [], 0, 0
    for line in src.read_text().splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("category") == "error":
            bad += 1
        elif row[key] in have:
            dup += 1
        else:
            have.add(row[key])
            add.append(json.dumps(row, ensure_ascii=False) + "\n")
    if add:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("a") as f:
            f.write("".join(add))
    return len(add), dup, bad


def cmd_merge(a) -> int:
    if a.download:
        download(a.job, "out")
    out = job_dir(a.job) / "out"
    for name, key in ((STREETS_RESULT, "street"), (CANDIDATES_RESULT, "core")):
        if (out / name).exists():
            added, dup, bad = merge_file(out / name, config.ENRICHED / name, key)
            print(f"{name}: {added:,} added, {dup:,} already cached, {bad:,} failed lookups skipped -> {config.rel(config.ENRICHED / name)}")
        else:
            print(f"{name}: no results")
    print("Do not merge while a lookup on this machine is appending to the same file.")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("export", help="list the names that still need a lookup")
    p.add_argument("job"); p.add_argument("--gemeente", action="append", help="only these gemeenten (names or CBS codes)")
    p.add_argument("--candidates", action="store_true", help="also the names that need a candidate list (after reconcile)")
    p.add_argument("--upload", action="store_true", help="put the job in the Azure container")
    p = sub.add_parser("run", help="run the lookups (on the Pi)")
    p.add_argument("job"); p.add_argument("--download", action="store_true", help="fetch the job's names from the Azure container first")
    p.add_argument("--upload", action="store_true", help="upload the results at the end"); p.add_argument("--workers", type=int, default=4)
    p.add_argument("--sync-every", type=float, metavar="MINUTES", help="also upload the results every so many minutes (implies --upload at the end)")
    p = sub.add_parser("merge", help="add the results to build/enriched")
    p.add_argument("job"); p.add_argument("--download", action="store_true", help="fetch the results from the Azure container first")
    for name in ("upload", "download"):
        p = sub.add_parser(name, help=f"{name} a job's files to/from the Azure container")
        p.add_argument("job"); p.add_argument("side", nargs="?", choices=["in", "out"], default=None)
    a = ap.parse_args(argv)
    if a.cmd in ("upload", "download"):
        for side in ([a.side] if a.side else ["in", "out"]):
            (upload if a.cmd == "upload" else download)(a.job, side)
        return 0
    return {"export": cmd_export, "run": cmd_run, "merge": cmd_merge}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
