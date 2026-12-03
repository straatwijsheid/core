"""Refuse to publish a map that is older than the one that is live (core#91).

`publish map` deploys whichever release tag it is given. Re-running an old tag replaces the live map with that older build without saying so (on 2026-12-01
v0.18 replaced v0.20 and the form's name lists went missing for two hours). Both the live site and the packaged map carry a PROVENANCE.json with the time
the build was made (`generated_at`); the package is refused when it is older than the live one, unless `allow_older` is set (a deliberate rollback, then
visible in the run's inputs). When the live time cannot be read (no PROVENANCE.json on a very old site, the fetch failed) it warns and goes on, as before.

Usage: python check_not_older.py LIVE_PROVENANCE_FILE_OR_EMPTY NEW_PROVENANCE_FILE   (environment: ALLOW_OLDER=true|false; GITHUB_STEP_SUMMARY optional)
Exit status 1 means: do not deploy.
"""
import datetime
import json
import os
import sys


def built_at(provenance):
    """The build time of a PROVENANCE.json, or None when it has none or cannot be read."""
    try:
        return datetime.datetime.fromisoformat(provenance["generated_at"].replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def describe(provenance):
    code = (provenance.get("code") or {}).get("commit", "?") if isinstance(provenance, dict) else "?"
    return f"built {provenance.get('generated_at', '?')} from code {code}" if isinstance(provenance, dict) else "unknown"


def decide(live, new, allow_older=False):
    """(deploy, message). `live` is the live PROVENANCE.json as a dict, or None when it could not be read."""
    if live is None or built_at(live) is None:
        return True, "The live map has no readable PROVENANCE.json: cannot tell whether this is a rollback; deploying as before."
    new_time = built_at(new)
    if new_time is None:
        return True, "The package has no readable build time: cannot tell whether this is a rollback; deploying as before."
    if new_time < built_at(live):
        if allow_older:
            return True, f"ROLLBACK (allow_older is set): live is {describe(live)}; deploying {describe(new)}."
        return False, (f"Refusing to deploy an OLDER map. Live: {describe(live)}. This package: {describe(new)}. "
                       "Re-run with the newest release (leave tag empty), or set allow_older to roll back on purpose.")
    return True, f"Live: {describe(live)}. Deploying: {describe(new)}."


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def main(argv):
    live_path, new_path = argv[1], argv[2]
    live = load(live_path) if live_path else None
    new = load(new_path) or {}
    ok, message = decide(live, new, os.environ.get("ALLOW_OLDER", "false").lower() == "true")
    print(message)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"### {'Deploying' if ok else 'Refused'}\n\n{message}\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
