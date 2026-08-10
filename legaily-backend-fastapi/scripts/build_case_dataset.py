"""Build indian_court_cases.json from REAL Indian Supreme Court judgments.

Replaces the previous dataset, which was generated placeholder data — titles
were Faker-style business lorem ("Deploy Granular E-Services",
"Disintermediate Cross-Platform Communities") and 10,000 rows shared only
4,334 distinct descriptions. Semantic search over that returned confident
nonsense.

Source: Indian Supreme Court Judgments, Registry of Open Data on AWS
        s3://indian-supreme-court-judgments  (public, no credentials needed)
        Scraped from the official eCourts portal. Licensed CC-BY-4.0.
        https://registry.opendata.aws/indian-supreme-court-judgments/

Only judgments carrying a real court-published summary (the `description`
column, i.e. the Supreme Court's own digital headnote) are included —
nothing here is synthesized. That is a hard constraint on size: the Court
only began publishing these around 2024, so earlier years contribute zero
usable rows no matter how many judgments they contain. Expect ~1,100
records, not 10,000. A smaller fully-real dataset is the point; padding it
with generated text would recreate the exact problem this replaces.

Run from legaily-backend-fastapi/:
    python -m scripts.build_case_dataset

Requires pyarrow (build-time only, see requirements.txt). After running,
re-run scripts/precompute_case_embeddings.py — the embeddings are tied to
the dataset.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "indian_court_cases.json"
BUCKET_URL = "https://indian-supreme-court-judgments.s3.ap-south-1.amazonaws.com"

# Years the Supreme Court has published digital headnotes for. Earlier years
# are deliberately omitted: their `description` column is empty, so they
# would contribute title-only rows with nothing meaningful to embed.
YEARS = [2024, 2025, 2026]

# Below this, the "description" is a fragment rather than a usable summary.
MIN_DESCRIPTION_CHARS = 80

ATTRIBUTION = {
    "name": "Indian Supreme Court Judgments",
    "source": "https://registry.opendata.aws/indian-supreme-court-judgments/",
    "origin": "Supreme Court of India via the eCourts portal",
    "license": "CC-BY-4.0",
    "note": (
        "Only judgments with a court-published summary are included; no text "
        "in this file is generated or paraphrased. See "
        "scripts/build_case_dataset.py."
    ),
}


def iso_date(value: str) -> str:
    """Source dates are DD-MM-YYYY; the frontend does `new Date(result.date)`,
    which does not parse that reliably. Normalize to YYYY-MM-DD, matching
    the format the previous dataset used."""
    for fmt in ("%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(value.strip(), fmt).date().isoformat()
        except (ValueError, AttributeError):
            continue
    return ""


def fetch_year(year: int):
    import pyarrow.parquet as pq

    url = f"{BUCKET_URL}/metadata/parquet/year={year}/metadata.parquet"
    print(f"  fetching {year} ...", end=" ", flush=True)
    response = requests.get(url, timeout=120)
    if response.status_code == 404:
        print("no data (skipped)")
        return []
    response.raise_for_status()

    tmp = ROOT / f".metadata_{year}.parquet"
    tmp.write_bytes(response.content)
    try:
        table = pq.read_table(
            tmp, columns=["case_id", "title", "description", "court", "decision_date", "citation"]
        )
        rows = table.to_pylist()
    finally:
        tmp.unlink(missing_ok=True)

    kept = []
    for row in rows:
        description = (row.get("description") or "").strip()
        title = (row.get("title") or "").strip()
        date = iso_date(row.get("decision_date") or "")
        if len(description) < MIN_DESCRIPTION_CHARS or not title or not date:
            continue
        kept.append(
            {
                "case_id": (row.get("case_id") or row.get("citation") or "").strip(),
                "case_title": title,
                "description": " ".join(description.split()),
                "court": (row.get("court") or "Supreme Court of India").strip(),
                "date": date,
            }
        )
    print(f"{len(kept)} usable of {len(rows)}")
    return kept


def main() -> None:
    try:
        import pyarrow  # noqa: F401
    except ImportError:
        sys.exit("pyarrow is required for this build script: pip install pyarrow")

    print(f"Building {OUTPUT_PATH.name} from {ATTRIBUTION['name']} ({ATTRIBUTION['license']})")
    cases = []
    for year in YEARS:
        cases.extend(fetch_year(year))

    if not cases:
        sys.exit("No usable records fetched — refusing to overwrite the existing dataset.")

    # Stable ordering + de-dupe on case_id, which repeats across volumes.
    seen = set()
    unique = []
    for case in sorted(cases, key=lambda c: (c["date"], c["case_id"])):
        if case["case_id"] in seen:
            continue
        seen.add(case["case_id"])
        unique.append(case)

    OUTPUT_PATH.write_text(
        json.dumps({"_source": ATTRIBUTION, "cases": unique}, indent=1, ensure_ascii=False),
        encoding="utf-8",
    )
    size_mb = OUTPUT_PATH.stat().st_size / 1_000_000
    print(f"\nwrote {OUTPUT_PATH.name}: {len(unique)} real cases, {size_mb:.1f}MB")
    print("next: python -m scripts.precompute_case_embeddings")


if __name__ == "__main__":
    main()
