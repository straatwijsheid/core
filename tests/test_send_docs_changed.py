"""Run with: python tests/test_send_docs_changed.py (no network)"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / ".github" / "scripts"))
import send_docs_changed as S

MANIFEST = {"pages": [
    {"repo": "code", "path": "README.md"}, {"repo": "code", "path": "docs/method.md"},
    {"repo": "knowledge", "path": "README.md"}, {"repo": "knowledge", "path": "REVIEWING.md"},
]}


def decide(files, event="push", key="code", before="a" * 40, after="b" * 40, manifest=MANIFEST):
    def changed(b, a):
        assert (b, a) == (before, after)
        return files() if callable(files) else files

    def fetch():
        if isinstance(manifest, Exception):
            raise manifest
        return manifest
    return S.decide(event, key, before, after, changed, fetch)


# a synced page changed
send, why = decide(["src/x.py", "docs/method.md"])
assert send and "docs/method.md" in why, why
# only other files changed: no rebuild
send, why = decide(["src/x.py", "gemeenten/a/b.json", "docs/notes-not-synced.md"])
assert not send, why
# the same path in the other repository is not this repository's page
assert not decide(["REVIEWING.md"], key="code")[0]
assert decide(["REVIEWING.md"], key="knowledge")[0]
assert decide(["README.md"], key="code")[0] and decide(["README.md"], key="knowledge")[0]
# nothing changed
assert not decide([])[0]
# a nested file of the same name is not the synced page
assert not decide(["gemeenten/README.md", "docs/README.md"])[0]
# started by hand or a schedule: rebuild
assert decide([], event="workflow_dispatch")[0]
# no base commit (first push, new branch)
assert S.decide("push", "code", "0" * 40, "b" * 40, None, None)[0]
assert S.decide("push", "code", "", "b" * 40, None, None)[0]
# cannot check: rebuild, and say so
send, why = decide([], manifest=OSError("offline"))
assert send and "OSError" in why and "to be safe" in why, why
send, why = decide([], manifest={"pages": [{"nope": 1}]})
assert send and "KeyError" in why, why
def broken_git():
    raise RuntimeError("bad object")
send, why = decide(broken_git)
assert send and "RuntimeError" in why, why
# paths are the manifest's, so a page added to the manifest counts at once
assert decide(["NEW.md"], manifest={"pages": [{"repo": "code", "path": "NEW.md"}]})[0]
print("ok")
