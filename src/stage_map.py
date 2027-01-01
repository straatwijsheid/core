"""Put a packaged tiled map on staging (https://maps-dev.straatwijsheid.nl). Package it first:
python src/build_map.py && python src/package_map.py

  python src/stage_map.py              marks the package as pre-production and writes build/dist/staging/site.zip; nothing is sent
  python src/stage_map.py --publish    also releases it in straatwijsheid/maps-dev (public) and runs that repository's deploy workflow
  python src/stage_map.py --idle       puts the placeholder back on staging (it is idle unless a candidate is being tried)

The staging copy gets a "Pre-production" banner, a noindex tag and a robots.txt that disallows everything; the production package is not changed."""
from __future__ import annotations

import argparse
import datetime as dt
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import config
import package_map

REPO = "straatwijsheid/maps-dev"
URL = "https://maps-dev.straatwijsheid.nl/"
NOINDEX = '<meta name="robots" content="noindex, nofollow">'
BANNER = ('<div style="position:fixed;top:45%;right:0;z-index:99;background:#fef3c7;color:#111;border:1px solid #f59e0b;'
          'font:12px system-ui,sans-serif;padding:3px 8px"><b>Pre-production.</b> Not the live map.</div>')
NOTES = """A candidate of the tiled map (straatwijsheid/core#45). Pre-production only.

Data: © OpenStreetMap contributors (ODbL), CBS/PDOK (CC-BY 4.0), Gemeente Rotterdam (CC-BY 4.0), Gemeente Amsterdam (CC0), Gemeente Leeuwarden, Haags Gemeentearchief, Wikidata (CC0); see https://github.com/straatwijsheid/core/blob/main/NOTICE.md"""


def mark(html: str) -> str:
    """The page marked as pre-production. Raises if the page has no head or body to mark: it must never go up unmarked."""
    head, body = '<meta charset="utf-8">', "<body>"
    if html.count(head) != 1 or html.count(body) != 1:
        raise ValueError("cannot mark the page as pre-production: unexpected page shape")
    return html.replace(head, head + "\n" + NOINDEX, 1).replace(body, body + "\n" + BANNER, 1)


def stage_zip(site: Path, out: Path) -> Path:
    work = out / "site"
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(site, work)
    page = work / "index.html"
    page.write_text(mark(page.read_text(encoding="utf-8")), encoding="utf-8")
    (work / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    zip_path = out / "site.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(work.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(work).as_posix())
    return zip_path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--publish", action="store_true", help=f"release in {REPO} and deploy to {URL}")
    ap.add_argument("--idle", action="store_true", help=f"deploy the placeholder to {URL}: no map files are served from staging")
    a = ap.parse_args(argv)
    if a.idle:
        subprocess.run(["gh", "workflow", "run", "deploy", "--repo", REPO], check=True)       # no tag: the placeholder
        print(f"placeholder: deploying to {URL}")
        return 0
    if not (package_map.SITE / "tiles").is_dir():
        sys.exit("No packaged tiled map: run  python src/build_map.py && python src/package_map.py  first.")
    zip_path = stage_zip(package_map.SITE, config.BUILD_DIR / "dist" / "staging")
    print(f"{zip_path} ({zip_path.stat().st_size / 1e6:.0f} MB)")
    if not a.publish:
        print("not sent: add --publish to put it on staging")
        return 0
    tag = "cand-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")
    subprocess.run(["gh", "release", "create", tag, str(zip_path), "--repo", REPO, "--prerelease", "--title", tag, "--notes", NOTES], check=True)
    subprocess.run(["gh", "workflow", "run", "deploy", "--repo", REPO, "-f", f"tag={tag}"], check=True)
    print(f"{tag}: deploying to {URL}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
