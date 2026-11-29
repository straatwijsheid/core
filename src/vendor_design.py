"""Copy the Straatwijsheid design tokens and fonts from a checkout of the website repository into src/map_design/.

  python src/vendor_design.py ../straatwijsheid-website

The website's branding/tokens.json is the single source of the design; the map keeps a copy so that building and serving it needs nothing
from the website. Run this after the tokens change, check the diff and commit it."""
import shutil
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent / "map_design"
WEIGHTS = ("regular", "semibold", "bold", "extrabold")


def main(website: Path) -> None:
    branding = website / "branding"
    if not (branding / "tokens.css").exists():
        sys.exit(f"{branding}/tokens.css not found: pass the path of a website repository checkout.")
    (OUT / "fonts").mkdir(parents=True, exist_ok=True)
    shutil.copy(branding / "tokens.css", OUT / "tokens.css")
    # the page refers to the fonts as assets/fonts/ (see build_map.py)
    (OUT / "fonts.css").write_text((branding / "fonts.css").read_text().replace("url('fonts/", "url('assets/fonts/"))
    for w in WEIGHTS:
        shutil.copy(branding / "fonts" / f"overpass-{w}.woff2", OUT / "fonts")
    shutil.copy(branding / "fonts" / "OFL.txt", OUT / "fonts")
    commit = subprocess.run(["git", "-C", str(website), "log", "-1", "--format=%h", "--", "branding/tokens.json", "branding/fonts"],
                            capture_output=True, text=True).stdout.strip()
    (OUT / "SOURCE.md").write_text(
        "Vendored from https://github.com/straatwijsheid/website, `branding/` (last change to the tokens or fonts: "
        f"`{commit or 'unknown'}`).\nDo not edit here: change the website's `tokens.json`, then run `python src/vendor_design.py <website checkout>`.\n"
        "The Overpass fonts are under the SIL Open Font License 1.1 (`fonts/OFL.txt`).\n")
    print(f"Copied the design from {branding} to {OUT}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]).resolve())
