"""Running the rules several at a time gives what one at a time gives. Run: .venv/bin/python tests/test_parallel_rules.py"""
import contextlib
import io
import os
import sys
import tempfile
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import filecache
import localized
import overrides as O
from rules import run
from test_overrides import entry

NAMES = ["a", "b", "c", "d", "e"]
DIFFERS = {"b", "d"}          # the fake rules whose layer is not the one on disk


def fake(n, changed, force=False):
    time.sleep(0.01 * (len(NAMES) - NAMES.index(n)))          # later rules finish first
    return f"{n} saw {sorted(changed)}\n", [n], n not in DIFFERS


def outcome(jobs, chain):
    saved = run.evaluate, run.ProcessPoolExecutor
    run.evaluate, run.ProcessPoolExecutor = fake, lambda workers, **_: ThreadPoolExecutor(workers)      # threads: the fake reaches them
    try:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            layers, changed = run.run_rules(NAMES, chain=chain, jobs=jobs)
        return [l for l in out.getvalue().splitlines() if not l.startswith("...")], layers, sorted(changed)
    finally:
        run.evaluate, run.ProcessPoolExecutor = saved


def test_a_chain_sees_every_changed_layer_below_it():
    lines, layers, changed = outcome(3, chain=True)
    assert lines == ["a saw []", "b saw []", "c saw ['b']", "d saw ['b']", "e saw ['b', 'd']"], lines
    assert list(layers) == NAMES and changed == ["b", "d"]
    assert (lines, layers, changed) == outcome(1, chain=True)


def test_without_a_chain_every_rule_sees_the_disk():
    lines, layers, _ = outcome(3, chain=False)
    assert lines == [f"{n} saw []" for n in NAMES] and list(layers) == NAMES
    assert lines == outcome(1, chain=False)[0]


def test_same_answers_compares_fields_and_translations_only():
    a, b = [entry("A", "Anna"), entry("B", "Bram")], [entry("B", "Bram"), dict(entry("A", "Anna"), gemeente="renamed")]
    assert O.same_answers(a, b) and not O.same_answers(a, a[:1]) and not O.same_answers(a, [a[0], entry("B", "Bo")])
    text = lambda nl: dict(entry("A", "Anna"), entity_description=localized.Text("a person", {"nl": nl}))
    assert O.same_answers([text("een")], [text("een")]) and not O.same_answers([text("een")], [text("twee")])


def test_a_file_is_read_once_until_it_changes():
    reads = []
    def loader(p):
        reads.append(p)
        return p.read_text()
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "x"
        p.write_text("one")
        assert filecache.read(p, loader) == "one" and filecache.read(p, loader) == "one" and len(reads) == 1
        p.write_text("three")
        os.utime(p, ns=(1, 1))
        assert filecache.read(p, loader) == "three" and len(reads) == 2


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("ok  ", name)
            except Exception:
                failed += 1
                print("FAIL", name)
                traceback.print_exc()
    sys.exit(1 if failed else 0)
