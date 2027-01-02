"""Write the flat CSV exports in output/: streets_classified.csv and buurt_themes.csv."""
import config
import json
import localized
from pathlib import Path

import geopandas as gpd
import pandas as pd

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tiers import TIER_NAMES, evidence_tier  # noqa: E402

OUT = config.OUTPUT

COLS = ["gemeente", "gemeente_code", "street", "wijk", "buurt", "category", "subcategory", "entity_label",
        "entity_description", "evidence_tier", "evidence_tier_name", "highway", "way_class", "confidence", "source", "source_url",
        "buurt_theme", "notes", "namesake_agreement"]


def main():
    final = pd.DataFrame(json.loads((config.ENRICHED / "streets_final.json").read_text()))
    if "evidence_tier" not in final:
        final["evidence_tier"] = [evidence_tier(r) for r in final.to_dict("records")]
    final["evidence_tier_name"] = final["evidence_tier"].map(TIER_NAMES)
    streets = gpd.read_file(config.RAW / "streets.geojson")[["gemeente_code", "name", "wijk"]]
    streets = streets.rename(columns={"name": "street"}).drop_duplicates(["gemeente_code", "street"])
    df = final.merge(streets, on=["gemeente_code", "street"], how="left")
    for c in COLS:
        if c not in df:
            df[c] = None
    # translations get their own column, only when some street has one; the plain column is the English
    extra = [f"{c}_{l}" for c in ("entity_description", "buurt_theme", "notes") for l in localized.OPTIONAL if f"{c}_{l}" in df]
    df = df[COLS + extra].sort_values(["gemeente", "gemeente_code", "wijk", "buurt", "street"])
    df.to_csv(OUT / "streets_classified.csv", index=False)

    import themes as themes_mod
    themes = themes_mod.with_codes(json.loads((config.ENRICHED / "buurt_themes_full.json").read_text()))["buurten"]
    rows = [localized.flatten({**{k: t.get(k) for k in ("gemeente", "gemeente_code", "buurt", "wijk", "theme", "category", "subcategory",
                                      "confidence", "source")},
             "example_streets": "; ".join(t.get("example_streets", []))}, "theme") for t in themes]
    pd.DataFrame(rows).to_csv(OUT / "buurt_themes.csv", index=False)
    print(f"streets_classified.csv: {len(df)} rows; buurt_themes.csv: {len(rows)} rows")


if __name__ == "__main__":
    main()
