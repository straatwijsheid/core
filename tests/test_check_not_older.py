"""Run with: python tests/test_check_not_older.py (no network)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / ".github" / "scripts"))
import check_not_older as C


def prov(ts):
    return {"generated_at": ts, "code": {"commit": "abc"}}


V20, V21 = prov("2026-12-01T19:50:00Z"), prov("2026-12-03T20:22:32Z")


def test_a_newer_map_is_deployed():
    assert C.decide(V20, V21)[0]


def test_the_same_map_again_is_deployed():
    assert C.decide(V21, V21)[0]


def test_an_older_map_is_refused_unless_allowed():
    ok, msg = C.decide(V21, V20)
    assert not ok and "OLDER" in msg
    ok, msg = C.decide(V21, V20, allow_older=True)
    assert ok and "ROLLBACK" in msg


def test_when_the_live_time_is_unknown_it_warns_and_goes_on():
    for live in (None, {}, {"generated_at": "garbage"}):
        ok, msg = C.decide(live, V20)
        assert ok and "cannot tell" in msg, live
    assert C.decide(V21, {})[0]


if __name__ == "__main__":
    fails = 0
    for n, f in sorted(globals().items()):
        if n.startswith("test_"):
            try:
                f(); print("ok  ", n)
            except Exception:
                import traceback; fails += 1; print("FAIL", n); traceback.print_exc()
    sys.exit(1 if fails else 0)
