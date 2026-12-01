"""Decide whether a push changed a page the website syncs, so the workflow can tell the website to rebuild (website#2).

The pages the website syncs are listed in its scripts/docs-manifest.json, the single source of that list; this script reads it from the website's
main branch and compares it with the files the push changed. It only decides: it writes `send=true` or `send=false` to the workflow's output file
and sends nothing. When it cannot tell (the manifest cannot be fetched, the push has no usable base commit), it says send, because an extra
rebuild costs a minute and a missed one leaves the site out of date.

Environment: DOCS_KEY ("code" or "knowledge": which repository's pages to look for), EVENT_NAME, BEFORE and AFTER (the push's commits),
GITHUB_OUTPUT. The same file is kept in both source repositories.
"""
import json
import os
import subprocess
import urllib.request

MANIFEST_URL = "https://raw.githubusercontent.com/straatwijsheid/website/main/scripts/docs-manifest.json"
NO_COMMIT = "0" * 40


def synced_paths(manifest, key):
    """The paths in this repository that the website syncs."""
    return {page["path"] for page in manifest["pages"] if page["repo"] == key}


def changed_docs(changed, manifest, key):
    """Which of the changed files are synced pages."""
    return sorted(set(changed) & synced_paths(manifest, key))


def decide(event, key, before, after, changed_files, fetch_manifest):
    """Return (send, reason). changed_files(before, after) and fetch_manifest() may raise: then we send."""
    if event != "push":
        return True, f"started by {event}: rebuilding without looking at the files"
    if not before or before == NO_COMMIT:
        return True, "the push has no base commit to compare with"
    try:
        manifest = fetch_manifest()
        docs = changed_docs(changed_files(before, after), manifest, key)
    except Exception as why:  # network, git or manifest format: do not guess, rebuild
        return True, f"could not check ({type(why).__name__}: {why}): rebuilding to be safe"
    if docs:
        return True, "changed pages the website syncs: " + ", ".join(docs)
    return False, "no page the website syncs changed"


def git_changed(before, after):
    # --no-renames lists both the old and the new path, so a moved or deleted page counts too.
    out = subprocess.run(["git", "diff", "--name-only", "--no-renames", before, after], check=True, capture_output=True, text=True).stdout
    return out.splitlines()


def fetch_manifest():
    with urllib.request.urlopen(MANIFEST_URL, timeout=20) as response:
        return json.load(response)


def main():
    send, reason = decide(os.environ["EVENT_NAME"], os.environ["DOCS_KEY"], os.environ.get("BEFORE", ""), os.environ.get("AFTER", ""),
                          git_changed, fetch_manifest)
    print(("Send: " if send else "Do not send: ") + reason)
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        out.write(f"send={'true' if send else 'false'}\n")


if __name__ == "__main__":
    main()
