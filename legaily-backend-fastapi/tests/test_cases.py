"""Tests for /api/cases/* — judgment reading, plain-language explanation,
and saved cases.

Indian Kanoon, Gemini, GoogleTranslator and Firestore are all mocked, so
this suite needs no token, no credentials and no network — and, importantly,
never spends a paisa of the prepaid balance.
"""
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.cases import service
from app.core import guards
from app.genai import kanoon as kanoon_mod
from app.main import app

client = TestClient(app)

CASE = {
    "case_id": "1735402",
    "case_title": "Ramesh Kumar vs State Of Haryana",
    "court": "Supreme Court of India",
    "date": "2024-03-11",
    "text": "The appellant was arrested.\n\nHeld: the State is liable.",
    "url": "https://indiankanoon.org/doc/1735402/",
    "cites": [],
    "cited_by": [],
    "source": "indiankanoon",
}


@pytest.fixture(autouse=True)
def _clear_caches():
    """Both caches are module-level and outlive a single test."""
    service._explain_cache.clear()
    kanoon_mod._doc_cache.clear()
    # Process-wide singletons — see the equivalent note in test_genai.py.
    guards.rate_limiter.reset()
    guards.kanoon_budget.reset()
    yield
    service._explain_cache.clear()
    kanoon_mod._doc_cache.clear()


def _configured(**kwargs):
    """Pretend a token exists and stub the document fetch."""
    return patch.object(kanoon_mod, "is_configured", return_value=True), patch.object(
        service.kanoon, "fetch_doc", new=AsyncMock(**kwargs)
    )


# --- GET /api/cases/{tid} --------------------------------------------------

def test_get_case_returns_the_judgment():
    tokened, fetch = _configured(return_value=CASE)

    with tokened, fetch:
        response = client.get("/api/cases/1735402")

    assert response.status_code == 200
    assert response.json()["case_title"] == "Ramesh Kumar vs State Of Haryana"
    assert response.json()["text"].startswith("The appellant")


def test_get_case_without_a_token_returns_503_not_a_crash():
    """There's no local equivalent to fall back to — the offline dataset
    holds headnotes, not full judgment text."""
    with patch.object(kanoon_mod, "is_configured", return_value=False):
        response = client.get("/api/cases/1735402")

    assert response.status_code == 503
    assert "Indian Kanoon token" in response.json()["error"]


def test_get_case_surfaces_a_502_when_indian_kanoon_fails():
    tokened, fetch = _configured(side_effect=kanoon_mod.KanoonError("403 balance spent"))

    with tokened, fetch:
        response = client.get("/api/cases/1735402")

    assert response.status_code == 502
    assert response.json() == {"error": "Could not fetch this judgment from Indian Kanoon."}


# --- POST /api/cases/{tid}/explain -----------------------------------------

def test_explain_generates_a_plain_language_summary():
    tokened, fetch = _configured(return_value=CASE)

    with tokened, fetch, patch.object(
        service, "generate_content", new=AsyncMock(return_value="The court said X.")
    ) as mock_llm:
        response = client.post("/api/cases/1735402/explain", json={})

    assert response.status_code == 200
    assert response.json()["explanation"] == "The court said X."
    assert response.json()["truncated"] is False
    # The judgment text must actually reach the model.
    assert "The appellant was arrested." in mock_llm.await_args[0][0]


def test_explain_strips_markdown_the_model_emits_anyway():
    """The prompt forbids Markdown, but the first live run came back with
    "### 1. What the dispute was about" — and the UI renders plain text, so
    the reader saw the hashes."""
    tokened, fetch = _configured(return_value=CASE)

    with tokened, fetch, patch.object(
        service,
        "generate_content",
        new=AsyncMock(return_value="### 1. What happened\n**The court** held *this*."),
    ):
        response = client.post("/api/cases/1735402/explain", json={})

    assert response.json()["explanation"] == "1. What happened\nThe court held this."


def test_explain_caches_so_a_second_read_is_free():
    tokened, fetch = _configured(return_value=CASE)

    with tokened, fetch, patch.object(
        service, "generate_content", new=AsyncMock(return_value="Same answer.")
    ) as mock_llm:
        client.post("/api/cases/1735402/explain", json={})
        client.post("/api/cases/1735402/explain", json={})

    mock_llm.assert_awaited_once()


def test_explain_reports_truncation_rather_than_hiding_it():
    """A summary of two-thirds of a judgment shouldn't look complete."""
    long_case = {**CASE, "text": "x" * (service.MAX_EXPLAIN_CHARS + 1)}
    tokened, fetch = _configured(return_value=long_case)

    with tokened, fetch, patch.object(
        service, "generate_content", new=AsyncMock(return_value="Summary.")
    ) as mock_llm:
        response = client.post("/api/cases/1735402/explain", json={})

    assert response.json()["truncated"] is True
    assert len(mock_llm.await_args[0][0]) < len(long_case["text"]) + 2000


def test_explain_translates_when_asked():
    translator = MagicMock()
    translator.translate.return_value = "न्यायालय ने कहा."
    tokened, fetch = _configured(return_value=CASE)

    with tokened, fetch, patch.object(
        service, "generate_content", new=AsyncMock(return_value="The court said X.")
    ), patch.object(service, "GoogleTranslator", return_value=translator):
        response = client.post("/api/cases/1735402/explain", json={"translation_language": "hi"})

    assert response.json()["translated_explanation"] == "न्यायालय ने कहा."
    assert response.json()["explanation"] == "The court said X."


def test_explain_keeps_the_explanation_when_translation_fails():
    tokened, fetch = _configured(return_value=CASE)

    with tokened, fetch, patch.object(
        service, "generate_content", new=AsyncMock(return_value="The court said X.")
    ), patch.object(service, "GoogleTranslator", side_effect=Exception("translate down")):
        response = client.post("/api/cases/1735402/explain", json={"translation_language": "hi"})

    assert response.status_code == 200
    assert response.json()["explanation"] == "The court said X."
    assert response.json()["translated_explanation"] is None


def test_explain_surfaces_502_when_gemini_fails():
    tokened, fetch = _configured(return_value=CASE)

    with tokened, fetch, patch.object(
        service, "generate_content", new=AsyncMock(side_effect=RuntimeError("quota"))
    ):
        response = client.post("/api/cases/1735402/explain", json={})

    assert response.status_code == 502
    assert response.json() == {"error": "Could not generate an explanation right now."}


def test_explain_rejects_a_judgment_with_no_readable_text():
    tokened, fetch = _configured(return_value={**CASE, "text": "   "})

    with tokened, fetch:
        response = client.post("/api/cases/1735402/explain", json={})

    assert response.status_code == 422


# --- Saved cases -----------------------------------------------------------

def _mock_firestore():
    """collection("saved_cases").document(uid).collection("cases") -> mock"""
    cases_col = MagicMock()
    firestore = MagicMock()
    firestore.collection.return_value.document.return_value.collection.return_value = cases_col
    return firestore, cases_col


def test_save_case_writes_to_a_per_user_subcollection():
    firestore, cases_col = _mock_firestore()

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.post(
            "/api/cases/saved",
            json={"userId": "user123", "case_id": "1735402", "case_title": "Ramesh Kumar"},
        )

    assert response.status_code == 200
    assert response.json() == {"message": "Case saved successfully"}
    firestore.collection.assert_called_once_with("saved_cases")
    firestore.collection.return_value.document.assert_called_once_with("user123")
    # Keyed by case id, so saving twice updates rather than duplicating.
    cases_col.document.assert_called_once_with("1735402")
    saved = cases_col.document.return_value.set.call_args[0][0]
    assert saved["case_id"] == "1735402"
    assert "userId" not in saved


def test_save_case_without_a_user_id_returns_400():
    response = client.post("/api/cases/saved", json={"case_id": "1"})

    assert response.status_code == 422  # userId is a required field


def test_list_saved_cases_returns_the_users_cases():
    firestore, cases_col = _mock_firestore()
    doc = MagicMock()
    doc.to_dict.return_value = {"case_id": "1735402", "case_title": "Ramesh Kumar"}
    cases_col.stream.return_value = [doc]

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.get("/api/cases/saved", params={"userId": "user123"})

    assert response.status_code == 200
    assert response.json()[0]["case_id"] == "1735402"


def test_list_saved_cases_without_a_user_id_returns_400():
    response = client.get("/api/cases/saved")

    assert response.status_code == 400
    assert response.json() == {"error": "User ID is required."}


def test_delete_saved_case_removes_it():
    firestore, cases_col = _mock_firestore()

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.delete("/api/cases/saved/1735402", params={"userId": "user123"})

    assert response.status_code == 200
    cases_col.document.assert_called_once_with("1735402")
    cases_col.document.return_value.delete.assert_called_once()


def test_saved_route_is_not_shadowed_by_the_case_id_route():
    """/api/cases/saved must not be captured by /api/cases/{tid} — if the
    route order regresses, this asks Indian Kanoon for a judgment called
    "saved"."""
    with patch.object(kanoon_mod, "is_configured", return_value=True), patch.object(
        service.kanoon, "fetch_doc", new=AsyncMock(return_value=CASE)
    ) as mock_fetch:
        client.get("/api/cases/saved", params={"userId": "u"})

    mock_fetch.assert_not_awaited()
