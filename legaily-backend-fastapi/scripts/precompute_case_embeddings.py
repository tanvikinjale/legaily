"""One-time (per dataset/model/dimension change) build step: embed every case
in indian_court_cases.json and save the matrix next to it as
case_embeddings.npy.

Why this exists: /ask previously loaded a ~250MB sentence-transformers model
and re-embedded all 10,000 cases at every process startup. Precomputing turns
that into a ~30MB np.load plus one API call per query.

Run from legaily-backend-fastapi/:
    python -m scripts.precompute_case_embeddings

Resumable: progress is checkpointed, so a 429/network death mid-run can be
restarted without redoing completed batches. Re-run after changing
GEMINI_EMBEDDING_MODEL or GEMINI_EMBEDDING_DIMENSIONS — the saved matrix is
only valid for the model+dimension that produced it.
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.genai.embeddings import MAX_BATCH, TASK_DOCUMENT, embed_texts  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT / "indian_court_cases.json"
OUTPUT_PATH = ROOT / "case_embeddings.npy"
CHECKPOINT_PATH = ROOT / "case_embeddings.partial.npy"


def case_text(case: dict) -> str:
    """Must stay identical to app/genai/case_search.py's version — if these
    drift, queries get compared against embeddings of different text."""
    return f"{case['case_title']} {case['description']}"


def main() -> None:
    # encoding is explicit: real judgment text contains non-ASCII (curly
    # quotes, ₹, diacritics in party names) and Path.read_text() defaults to
    # the locale codec, which is cp1252 on Windows and raises on those bytes.
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))["cases"]
    texts = [case_text(c) for c in cases]
    total = len(texts)
    print(f"{total} cases | model={settings.gemini_embedding_model} | dim={settings.gemini_embedding_dimensions}")

    done = 0
    chunks = []
    if CHECKPOINT_PATH.exists():
        existing = np.load(CHECKPOINT_PATH)
        chunks.append(existing)
        done = existing.shape[0]
        print(f"resuming from checkpoint at {done}/{total}")

    while done < total:
        batch = texts[done : done + MAX_BATCH]
        matrix = embed_texts(batch, task_type=TASK_DOCUMENT)
        chunks.append(matrix)
        done += len(batch)
        np.save(CHECKPOINT_PATH, np.vstack(chunks))
        print(f"  {done}/{total}", flush=True)

    final = np.vstack(chunks)
    assert final.shape == (total, settings.gemini_embedding_dimensions), f"unexpected shape {final.shape}"
    np.save(OUTPUT_PATH, final)
    CHECKPOINT_PATH.unlink(missing_ok=True)
    size_mb = OUTPUT_PATH.stat().st_size / 1_000_000
    print(f"wrote {OUTPUT_PATH.name}  shape={final.shape}  {size_mb:.1f}MB")


if __name__ == "__main__":
    main()
