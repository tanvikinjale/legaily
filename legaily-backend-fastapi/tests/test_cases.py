"""Tests for /api/cases/* — judgment reading, plain-language explanation,
and saved cases.

Indian Kanoon, Gemini and Firestore are all mocked, so
this suite needs no token, no credentials and no network — and, importantly,
never spends a paisa of the prepaid balance.
"""
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from google.api_core.exceptions import AlreadyExists, NotFound
from google.genai import errors as genai_errors

from app.cases import service
from app.core import guards
from app.genai import kanoon as kanoon_mod
from app.main import app
from app.profile import service as profile_service
from app.profile.schemas import ROLES

client = TestClient(app)
pytestmark = pytest.mark.usefixtures("signed_in")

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

@pytest.fixture(autouse=True)
def profile():
    """Stands in for Firestore, which the explainer reads the role from."""
    with patch.object(profile_service, "get_profile", return_value={"role": ""}) as mock:
        yield mock


def _gemini(answer="The court said X.", quotes=()):
    raw = json.dumps({"answer": answer, "sources": [{"quote": q} for q in quotes]})
    return patch.object(service, "generate_content", new=AsyncMock(return_value=raw))


def _explain(case=CASE, gemini=None, **body):
    tokened, fetch = _configured(return_value=case)
    with tokened, fetch, gemini or _gemini() as llm:
        return client.post("/api/cases/1735402/explain", json=body), llm


def test_explain_generates_a_plain_language_summary():
    response, llm = _explain()

    assert response.status_code == 200
    assert response.json() == {
        "explanation": "The court said X.", "truncated": False, "sources": [], "written_for": None,
    }
    # The judgment text must actually reach the model.
    assert llm.await_args.args[0][0] == CASE["text"]


def test_explain_strips_markdown_the_model_emits_anyway():
    response, _ = _explain(gemini=_gemini("### 1. What happened\n**The court** held *this*."))
    assert response.json()["explanation"] == "1. What happened\nThe court held this."


def test_explain_checks_its_quotes_and_says_where_they_are():
    response, _ = _explain(
        gemini=_gemini(quotes=["the State is liable", "arrested. Held: the State", "The State is not liable"])
    )
    assert [(s["status"], s["paragraph"]) for s in response.json()["sources"]] == [
        ("verified", 1), ("verified", 0), ("not_found", None),
    ]


def test_explain_caches_per_language_and_role(profile):
    with _gemini() as llm:
        for role, language in [("", "en"), ("", "en"), ("", "hi"), ("Advocate", "en"), ("Other", "en")]:
            profile.return_value = {"role": role}
            _explain(gemini=patch.object(service, "generate_content", new=llm), translation_language=language)
    assert llm.await_count == 3  # "Other" reads the same plain version as ""


def test_a_long_judgment_is_sent_whole():
    """The first 60,000 characters used to be all that was sent, which cut
    off the decision."""
    text = "x" * 300_000 + "\n\nThe appeal is allowed."
    response, llm = _explain(case={**CASE, "text": text})
    assert llm.await_args.args[0][0] == text
    assert response.json()["truncated"] is False


def test_an_enormous_judgment_loses_its_middle_not_its_decision():
    text = "START " + "x" * (service.MAX_EXPLAIN_CHARS + 10) + " The appeal is allowed."
    response, llm = _explain(case={**CASE, "text": text})
    sent = llm.await_args.args[0][0]
    assert sent.startswith("START") and sent.endswith("The appeal is allowed.")
    assert "left out here" in sent and len(sent) < service.MAX_EXPLAIN_CHARS + 200
    assert response.json()["truncated"] is True


def test_explain_is_written_in_the_language_and_for_the_role(profile):
    profile.return_value = {"role": "Advocate"}
    response, llm = _explain(translation_language="hi")

    instruction = llm.await_args.kwargs["system_instruction"]
    assert "in Hindi" in instruction and "Ratio" in instruction
    assert "no legal training" not in instruction
    assert response.json()["written_for"] == "Advocate"
    profile.assert_called_once_with("user123")


def test_explain_audiences_are_real_profile_roles():
    assert set(service.AUDIENCES) <= set(ROLES)


def test_explain_rejects_an_unknown_language():
    response, llm = _explain(translation_language="xx")
    assert response.status_code == 400
    llm.assert_not_awaited()


@pytest.mark.parametrize(
    "error,status,words",
    [
        (RuntimeError("x"), 502, "Could not generate an explanation right now."),
        (genai_errors.APIError(503, {"error": {}}), 503, "busy"),
        (genai_errors.APIError(429, {"error": {}}), 503, "usage limit"),
    ],
)
def test_explain_failures_are_readable(error, status, words):
    response, _ = _explain(
        gemini=patch.object(service, "generate_content", new=AsyncMock(side_effect=error))
    )
    assert response.status_code == status and words in response.json()["error"]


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
            json={"case_id": "1735402", "case_title": "Ramesh Kumar"},
        )

    assert response.status_code == 200
    assert response.json() == {"message": "Case saved successfully"}
    firestore.collection.assert_called_once_with("saved_cases")
    firestore.collection.return_value.document.assert_called_once_with("user123")
    # Keyed by case id, so saving twice updates rather than duplicating.
    cases_col.document.assert_called_once_with("1735402")
    saved = cases_col.document.return_value.create.call_args[0][0]
    assert saved["case_id"] == "1735402"
    assert saved["saved_at"].endswith("+00:00")
    assert "userId" not in saved


def test_saving_a_case_again_keeps_its_note():
    firestore, cases_col = _mock_firestore()
    cases_col.document.return_value.create.side_effect = AlreadyExists("exists")

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.post("/api/cases/saved", json={"case_id": "1735402"})

    assert response.status_code == 200
    cases_col.document.return_value.set.assert_not_called()


@pytest.mark.parametrize("case_id", ["", "a/b", "x" * 101])
def test_save_rejects_unusable_case_ids(case_id):
    assert client.post("/api/cases/saved", json={"case_id": case_id}).status_code == 422


def test_saved_cases_are_newest_first_and_know_their_source():
    firestore, cases_col = _mock_firestore()
    stored = [
        {"case_id": "1"},  # saved before saved_at and note existed
        {"case_id": "2", "saved_at": "2026-12-01T00:00:00+00:00"},
        {"case_id": "2024 INSC 1055", "saved_at": "2026-12-02T00:00:00+00:00", "note": "n"},
    ]
    cases_col.stream.return_value = [MagicMock(**{"to_dict.return_value": c}) for c in stored]

    with patch.object(service, "get_firestore_client", return_value=firestore):
        cases = client.get("/api/cases/saved").json()

    assert [(c["case_id"], c["source"], c["note"]) for c in cases] == [
        ("2024 INSC 1055", "local", "n"), ("2", "indiankanoon", ""), ("1", "indiankanoon", ""),
    ]


def test_a_note_is_saved_on_the_users_own_case():
    firestore, cases_col = _mock_firestore()

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.patch(
            "/api/cases/saved/2024%20INSC%201055", json={"note": " For the Sharma matter "}
        )

    assert response.status_code == 200
    firestore.collection.return_value.document.assert_called_once_with("user123")
    cases_col.document.assert_called_once_with("2024 INSC 1055")
    cases_col.document.return_value.update.assert_called_once_with({"note": "For the Sharma matter"})


def test_a_note_needs_a_saved_case_and_has_a_limit():
    firestore, cases_col = _mock_firestore()
    cases_col.document.return_value.update.side_effect = NotFound("missing")

    with patch.object(service, "get_firestore_client", return_value=firestore):
        assert client.patch("/api/cases/saved/1", json={"note": "n"}).status_code == 404
        assert client.patch("/api/cases/saved/1", json={"note": "x" * 1001}).status_code == 422


def test_an_offline_case_id_never_costs_a_judgment_lookup():
    tokened, fetch = _configured(return_value=CASE)
    with tokened, fetch as paid:
        assert client.get("/api/cases/2024%20INSC%201055").status_code == 404
    paid.assert_not_awaited()


def test_list_saved_cases_returns_the_users_cases():
    firestore, cases_col = _mock_firestore()
    doc = MagicMock()
    doc.to_dict.return_value = {"case_id": "1735402", "case_title": "Ramesh Kumar"}
    cases_col.stream.return_value = [doc]

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.get("/api/cases/saved")

    assert response.status_code == 200
    assert response.json()[0]["case_id"] == "1735402"


def test_delete_saved_case_removes_it():
    firestore, cases_col = _mock_firestore()

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.delete("/api/cases/saved/1735402")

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
        client.get("/api/cases/saved")

    mock_fetch.assert_not_awaited()
