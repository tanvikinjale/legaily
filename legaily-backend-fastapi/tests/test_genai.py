"""Tests for the GenAI endpoints (app/genai/*) — /ask and /process_pdf/.

All Gemini calls are mocked — no network, credentials, or
precomputed-embeddings artifact needed to run this suite. The route-level
collaborators (search_cases, answer_about_document) are now coroutines, so mocks
use AsyncMock rather than MagicMock.
"""
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core import guards
from app.genai import rag as rag_mod
from app.genai import case_search as case_search_mod
from app.genai import chatbot as chatbot_mod
from app.genai import schemas as genai_schemas
from app.genai import embeddings as embeddings_mod
from app.genai import kanoon as kanoon_mod
from app.genai import router as genai_router
from app.genai import search_terms as search_terms_mod
from app.main import app
from app.profile import service as profile_service
from app.profile.schemas import ROLES

client = TestClient(app)
pytestmark = pytest.mark.usefixtures("signed_in")


@pytest.fixture(autouse=True)
def _clear_kanoon_cache():
    """kanoon's LRU is module-level and survives between tests — a cached
    entry from one test would silently satisfy the next one's request and
    make a "did we call the API" assertion pass for the wrong reason."""
    kanoon_mod._cache.clear()
    kanoon_mod._doc_cache.clear()
    # The rate limiter and daily budget are process-wide singletons; without
    # this, a suite of 90-odd requests trips the 20/minute limit partway
    # through and later tests fail for reasons unrelated to what they test.
    guards.rate_limiter.reset()
    guards.kanoon_budget.reset()
    yield
    kanoon_mod._cache.clear()
    kanoon_mod._doc_cache.clear()


# --- POST /ask ------------------------------------------------------------

def test_ask_returns_cases_with_total_and_page():
    """Shape gained `found`/`pagenum` when pagination landed — it was
    {"cases": [...]} alone when this endpoint was first migrated."""
    fake_cases = [{"case_title": "Foo v. Bar", "description": "a property dispute"}]

    with patch.object(
        genai_router, "search_cases", new=AsyncMock(return_value=(fake_cases, 42))
    ) as mock_search:
        response = client.post("/ask", json={"query": "property dispute"})

    assert response.status_code == 200
    assert response.json() == {"cases": fake_cases, "found": 42, "pagenum": 0}
    mock_search.assert_awaited_once_with(
        "property dispute", doctypes=None, fromdate=None, todate=None, pagenum=0
    )


def test_ask_passes_indian_kanoon_filters_and_page_through():
    with patch.object(
        genai_router, "search_cases", new=AsyncMock(return_value=([], 0))
    ) as mock_search:
        response = client.post(
            "/ask",
            json={
                "query": "bail",
                "doctypes": "supremecourt",
                "fromdate": "01-01-2024",
                "todate": "31-12-2024",
                "pagenum": 3,
            },
        )

    assert response.status_code == 200
    assert response.json()["pagenum"] == 3
    mock_search.assert_awaited_once_with(
        "bail",
        doctypes="supremecourt",
        fromdate="01-01-2024",
        todate="31-12-2024",
        pagenum=3,
    )


def test_ask_empty_query_returns_400_detail_shape_like_old_main():
    # This endpoint uses HTTPException's default {"detail": ...} shape —
    # NOT the {"error": ...} convention the Node-ported routes use.
    response = client.post("/ask", json={"query": ""})

    assert response.status_code == 400
    assert response.json() == {"detail": "No query provided"}


def test_ask_503_is_readable_and_keeps_setup_details_in_the_log(caplog):
    missing = RuntimeError("case_embeddings.npy not found — run the script")

    with patch.object(genai_router, "search_cases", new=AsyncMock(side_effect=missing)):
        response = client.post("/ask", json={"query": "bail"})

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "Case search is unavailable right now. Please try again later."
    )
    assert "INDIAN_KANOON_API_TOKEN" in caplog.text and "case_embeddings.npy" in caplog.text


def test_ask_says_when_the_daily_limit_is_the_reason():
    with patch.object(kanoon_mod, "is_configured", return_value=True), patch.object(
        kanoon_mod, "search", new=AsyncMock(side_effect=kanoon_mod.KanoonBudgetError("cap"))
    ), patch.object(
        case_search_mod, "search_local_cases", new=AsyncMock(side_effect=RuntimeError("no npy"))
    ):
        response = client.post("/ask", json={"query": "bail"})

    assert response.status_code == 503
    assert "limit" in response.json()["detail"] and "tomorrow" in response.json()["detail"]


SUGGESTIONS = {
    "suggestions": [
        {"terms": "unlawful eviction tenant", "meaning": "Eviction without following the law"},
        {"terms": " ", "meaning": "blank"},
    ]
}


def test_suggest_turns_a_description_into_searches_without_searching():
    with patch.object(
        search_terms_mod, "generate_content", new=AsyncMock(return_value=json.dumps(SUGGESTIONS))
    ), patch.object(kanoon_mod, "search", new=AsyncMock()) as paid_search:
        response = client.post("/ask/suggest", json={"query": "my landlord threw me out"})

    assert response.json() == {"suggestions": SUGGESTIONS["suggestions"][:1]}
    paid_search.assert_not_awaited()


@pytest.mark.parametrize("text", ["  ", "x" * 1001])
def test_suggest_rejects_blank_or_very_long_text(text):
    with patch.object(search_terms_mod, "generate_content", new=AsyncMock()) as gen:
        assert client.post("/ask/suggest", json={"query": text}).status_code == 400
    gen.assert_not_awaited()


def test_suggest_failure_is_a_readable_503():
    with patch.object(
        search_terms_mod, "generate_content", new=AsyncMock(side_effect=RuntimeError("x"))
    ):
        response = client.post("/ask/suggest", json={"query": "bail"})
    assert response.status_code == 503 and "still search" in response.json()["detail"]


def test_ask_missing_query_field_returns_422_like_old_main():
    response = client.post("/ask", json={})

    assert response.status_code == 422


# --- Indian Kanoon client (app/genai/kanoon.py) ----------------------------
#
# Mocked at the HTTP seam (kanoon._client) — no token, no network, no cost.
# A real search call is billed at Rs 0.50, so nothing here may reach the API.

# Shaped like a real docs[] element; `headline` carries the <b> highlight
# markup Indian Kanoon wraps matched terms in.
IK_DOC = {
    "tid": 123456,
    "title": "Ramesh Kumar vs State Of Haryana",
    "headline": "the question of <b>custodial death</b> and compensation &amp; liability",
    "docsource": "Supreme Court of India",
    "publishdate": "2024-03-11",
    "docsize": 48210,
}


def _fake_response(payload, status_code=200):
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = payload
    response.text = str(payload)
    return response


def _patched_client(payload, status_code=200):
    """kanoon.get_client() returns the module-level _client when one exists,
    so injecting a mock there intercepts every request."""
    fake = MagicMock()
    fake.post = AsyncMock(return_value=_fake_response(payload, status_code))
    return patch.object(kanoon_mod, "_client", fake), fake


def test_kanoon_normalize_maps_onto_the_existing_case_shape():
    case = kanoon_mod.normalize(IK_DOC)

    assert case["case_id"] == "123456"
    assert case["case_title"] == "Ramesh Kumar vs State Of Haryana"
    assert case["court"] == "Supreme Court of India"
    assert case["date"] == "2024-03-11"
    assert case["url"] == "https://indiankanoon.org/doc/123456/"
    assert case["source"] == "indiankanoon"


def test_kanoon_normalize_strips_highlight_markup_and_unescapes_entities():
    """The snippet is rendered as plain text in the UI, not via
    dangerouslySetInnerHTML — so the tags have to come off server-side."""
    case = kanoon_mod.normalize(IK_DOC)

    assert case["description"] == "the question of custodial death and compensation & liability"
    assert "<b>" not in case["description"]


def test_kanoon_normalize_tolerates_a_missing_date():
    """The date key isn't in Indian Kanoon's published docs — a missing one
    is a cosmetic gap, not a reason to drop the result."""
    case = kanoon_mod.normalize({"tid": 1, "title": "X", "headline": "y", "docsource": "z"})

    assert case["date"] == ""
    assert case["case_title"] == "X"


def test_kanoon_search_folds_filters_into_form_input():
    """Filters sent as separate query parameters are silently ignored by the
    live API — measured, see kanoon.build_form_input. They must be inline."""
    patcher, fake = _patched_client({"docs": [IK_DOC], "found": "1 - 10 of 1204"})

    with patcher:
        cases, found = asyncio.run(
            kanoon_mod.search(
                "custodial death",
                doctypes="supremecourt",
                fromdate="01-01-2024",
                todate="31-12-2024",
            )
        )

    assert len(cases) == 1
    assert found == 1204
    path, kwargs = fake.post.call_args[0][0], fake.post.call_args[1]
    assert path == "/search/"
    assert kwargs["params"] == {
        "formInput": (
            "custodial death doctypes:supremecourt "
            "fromdate:01-01-2024 todate:31-12-2024"
        ),
        "pagenum": "0",
    }


def test_kanoon_search_omits_unset_filters():
    patcher, fake = _patched_client({"docs": []})

    with patcher:
        asyncio.run(kanoon_mod.search("bail"))

    assert fake.post.call_args[1]["params"] == {"formInput": "bail", "pagenum": "0"}


def test_build_form_input_includes_only_the_filters_given():
    assert kanoon_mod.build_form_input("bail", doctypes="delhi") == "bail doctypes:delhi"
    assert kanoon_mod.build_form_input("  bail  ") == "bail"
    assert (
        kanoon_mod.build_form_input("bail", todate="31-12-2024")
        == "bail todate:31-12-2024"
    )


def test_kanoon_search_sends_requested_page():
    patcher, fake = _patched_client({"docs": [], "found": 0})

    with patcher:
        asyncio.run(kanoon_mod.search("bail", pagenum=2))

    assert fake.post.call_args[1]["params"]["pagenum"] == "2"


def test_kanoon_search_falls_back_to_page_size_when_found_is_unreadable():
    """`found` drives a cosmetic count — a garbled one shouldn't fail the
    whole search."""
    patcher, _ = _patched_client({"docs": [IK_DOC], "found": "lots"})

    with patcher:
        cases, found = asyncio.run(kanoon_mod.search("bail"))

    assert found == len(cases) == 1


@pytest.mark.parametrize(
    "raw,expected",
    [
        # The real shape, observed live. int() on this raised, and the old
        # except-branch silently reported the page size as the total —
        # so "showing 10 of 10" and no Load more button, ever.
        ("1 - 10 of 16430", 16430),
        ("11 - 20 of 1,204", 1204),
        (42, 42),
        ("57", 57),
        (None, 7),
        ("no idea", 7),
    ],
)
def test_parse_found_reads_indian_kanoons_human_readable_total(raw, expected):
    assert kanoon_mod._parse_found(raw, 7) == expected


def test_kanoon_search_caches_repeat_queries():
    """Every uncached search costs Rs 0.50 — a user re-submitting the same
    query must not be billed twice."""
    patcher, fake = _patched_client({"docs": [IK_DOC]})

    with patcher:
        first = asyncio.run(kanoon_mod.search("bail"))
        second = asyncio.run(kanoon_mod.search("bail"))

    assert first == second
    fake.post.assert_awaited_once()


def test_kanoon_search_raises_on_non_200():
    patcher, _ = _patched_client({"error": "insufficient balance"}, status_code=403)

    with patcher, pytest.raises(kanoon_mod.KanoonError):
        asyncio.run(kanoon_mod.search("bail"))


def test_kanoon_search_raises_when_payload_has_no_docs():
    """Their errors can come back as a 200 with a JSON error body, so a
    status check alone isn't enough."""
    patcher, _ = _patched_client({"error": "daily limit reached"})

    with patcher, pytest.raises(kanoon_mod.KanoonError):
        asyncio.run(kanoon_mod.search("bail"))


# --- fetch_doc (full judgment) ---------------------------------------------

IK_FULL_DOC = {
    "tid": 1735402,
    "title": "Ramesh Kumar vs State Of Haryana",
    "docsource": "Supreme Court of India",
    "publishdate": "2024-03-11",
    "doc": (
        "<div><script>tracker()</script><p>The appellant was arrested on 3 May.</p>"
        "<p>Held: the State is <b>liable</b> &amp; must compensate.</p></div>"
    ),
    # `cites`/`citedby` are what the live API actually returns — their docs
    # call these citeList/citedbyList, which produced empty lists on every
    # real judgment until it was checked against a live response.
    "cites": [{"tid": 111, "title": "D.K. Basu vs State Of West Bengal"}],
    "citedby": [{"tid": 222, "title": "Later Case vs Someone"}],
    "numcites": 16,
    "numcitedby": 690,
}


def test_fetch_doc_flattens_html_into_paragraphs():
    patcher, _ = _patched_client(IK_FULL_DOC)

    with patcher:
        case = asyncio.run(kanoon_mod.fetch_doc("1735402"))

    assert case["text"] == (
        "The appellant was arrested on 3 May.\n\n"
        "Held: the State is liable & must compensate."
    )
    # <script> bodies are text to the parser but noise to a reader.
    assert "tracker()" not in case["text"]


def test_fetch_doc_reflows_hard_wrapped_judgments():
    """Older judgments arrive as one <p> per hard-wrapped source line, not
    per paragraph — rendering those with blank lines between gives a column
    one clause wide. Short lines still end a paragraph."""
    wrapped = "".join(
        f"<p>{line}</p>"
        for line in [
            "Constitution of India, 1950-Article 32-Letter of a mother",
            "informing Supreme Court death of her son in custody-Writ",
            "petition-Appreciation of evidence-Whether the death of",
            "petitioner's son in police custody.",
            "The next paragraph begins here and runs to the wrap width of",
            "the original printed page before ending.",
        ]
        # Padding so the document trips the "looks hard wrapped" check.
        + [f"a line of roughly sixty characters used purely as filler {i}" for i in range(8)]
    )
    patcher, _ = _patched_client({"tid": 1, "title": "X", "doc": wrapped})

    with patcher:
        case = asyncio.run(kanoon_mod.fetch_doc("1"))

    paragraphs = case["text"].split("\n\n")
    assert paragraphs[0] == (
        "Constitution of India, 1950-Article 32-Letter of a mother "
        "informing Supreme Court death of her son in custody-Writ "
        "petition-Appreciation of evidence-Whether the death of "
        "petitioner's son in police custody."
    )
    assert paragraphs[1].startswith("The next paragraph begins here")


def test_fetch_doc_leaves_genuinely_paragraphed_text_alone():
    """The reflow must not glue real paragraphs together — hence the
    hard-wrap detection gate."""
    long_para = "This is a full paragraph of judgment text that runs well beyond any plausible hard wrap width and stands on its own as a unit of meaning."
    doc = "".join(f"<p>{long_para} Number {i}.</p>" for i in range(12))
    patcher, _ = _patched_client({"tid": 1, "title": "X", "doc": doc})

    with patcher:
        case = asyncio.run(kanoon_mod.fetch_doc("1"))

    assert len(case["text"].split("\n\n")) == 12


def test_fetch_doc_maps_citation_lists():
    patcher, _ = _patched_client(IK_FULL_DOC)

    with patcher:
        case = asyncio.run(kanoon_mod.fetch_doc("1735402"))

    assert case["cites"] == [
        {
            "case_id": "111",
            "case_title": "D.K. Basu vs State Of West Bengal",
            "url": "https://indiankanoon.org/doc/111/",
        }
    ]
    assert case["cited_by"][0]["case_id"] == "222"
    assert case["url"] == "https://indiankanoon.org/doc/1735402/"
    # Returned lists are capped; the totals are far larger and worth showing.
    assert (case["num_cites"], case["num_cited_by"]) == (16, 690)


def test_fetch_doc_still_reads_the_documented_citation_key_names():
    """Their docs say citeList/citedbyList. The live API says cites/citedby.
    Accept both rather than betting on one."""
    payload = {
        "tid": 1,
        "title": "X",
        "doc": "<p>text</p>",
        "citeList": [{"tid": 111, "title": "Documented Name"}],
    }
    patcher, _ = _patched_client(payload)

    with patcher:
        case = asyncio.run(kanoon_mod.fetch_doc("1"))

    assert case["cites"][0]["case_title"] == "Documented Name"


def test_fetch_doc_caches_repeat_reads():
    """Each uncached document read costs Rs 0.20."""
    patcher, fake = _patched_client(IK_FULL_DOC)

    with patcher:
        asyncio.run(kanoon_mod.fetch_doc("1735402"))
        asyncio.run(kanoon_mod.fetch_doc("1735402"))

    fake.post.assert_awaited_once()


def test_fetch_doc_raises_when_payload_has_no_doc():
    patcher, _ = _patched_client({"error": "insufficient balance"})

    with patcher, pytest.raises(kanoon_mod.KanoonError):
        asyncio.run(kanoon_mod.fetch_doc("1735402"))


# --- search_cases dispatcher (live -> local fallback) ----------------------

def test_search_cases_uses_local_dataset_when_no_token_configured():
    local = [{"case_title": "Local case", "source": "local"}]

    with patch.object(kanoon_mod, "is_configured", return_value=False), patch.object(
        case_search_mod, "search_local_cases", new=AsyncMock(return_value=local)
    ), patch.object(case_search_mod.kanoon, "search", new=AsyncMock()) as mock_ik:
        cases, found = asyncio.run(case_search_mod.search_cases("bail"))

    assert cases == local
    assert found == 1
    mock_ik.assert_not_awaited()


def test_search_cases_prefers_indian_kanoon_when_configured():
    live = ([{"case_title": "Live case", "source": "indiankanoon"}], 900)

    with patch.object(kanoon_mod, "is_configured", return_value=True), patch.object(
        case_search_mod.kanoon, "search", new=AsyncMock(return_value=live)
    ), patch.object(case_search_mod, "search_local_cases", new=AsyncMock()) as mock_local:
        result = asyncio.run(case_search_mod.search_cases("bail", doctypes="supremecourt"))

    assert result == live
    mock_local.assert_not_awaited()


def test_search_cases_falls_back_to_local_when_indian_kanoon_fails():
    """A spent prepaid balance or a bad token shouldn't take case search
    down — it should quietly degrade to the offline dataset."""
    local = [{"case_title": "Local case", "source": "local"}]

    with patch.object(kanoon_mod, "is_configured", return_value=True), patch.object(
        case_search_mod.kanoon,
        "search",
        new=AsyncMock(side_effect=kanoon_mod.KanoonError("403 insufficient balance")),
    ), patch.object(case_search_mod, "search_local_cases", new=AsyncMock(return_value=local)):
        cases, _ = asyncio.run(case_search_mod.search_cases("bail"))

    assert cases == local


def test_search_cases_returns_nothing_for_page_two_of_the_local_fallback():
    """The local path has one page of top-k results. Returning it again
    under "Load more" would silently duplicate every row."""
    with patch.object(kanoon_mod, "is_configured", return_value=False), patch.object(
        case_search_mod, "search_local_cases", new=AsyncMock()
    ) as mock_local:
        cases, found = asyncio.run(case_search_mod.search_cases("bail", pagenum=1))

    assert (cases, found) == ([], 0)
    mock_local.assert_not_awaited()


def test_search_local_cases_tags_results_as_local():
    """The UI needs to know these are offline Supreme-Court-only results
    rather than a silent downgrade from the live source."""
    fake_cases = [{"case_title": "A"}, {"case_title": "B"}]

    with patch.object(case_search_mod, "_load", return_value=(fake_cases, np.zeros((2, 2)))), patch.object(
        case_search_mod, "aembed_query", new=AsyncMock(return_value=np.zeros(2))
    ), patch.object(case_search_mod, "top_k", return_value=[1]):
        result = asyncio.run(case_search_mod.search_local_cases("bail"))

    assert result == [{"case_title": "B", "source": "local"}]
    # The module-level case cache must not be mutated in place.
    assert fake_cases[1] == {"case_title": "B"}


# --- POST /chatbot ---------------------------------------------------------
# This route was referenced by QueryPage.jsx from the start and never existed
# on any backend until now, so there is no legacy shape to preserve — only
# the one the frontend already renders.

CHAT_JSON = json.dumps(
    {
        "lawyer_response": "You have the right to be told why you were detained.",
        "potential_charges": ["Wrongful confinement"],
        "rights": ["To be produced before a magistrate within 24 hours"],
        "next_steps": ["Contact the District Legal Services Authority"],
    }
)


@pytest.fixture(autouse=True)
def profile():
    """Stands in for Firestore, which the route reads the user's role from."""
    with patch.object(profile_service, "get_profile", return_value={"role": ""}) as mock:
        yield mock


def test_chatbot_returns_the_four_fields_querypage_renders():
    with patch.object(chatbot_mod, "generate_content", new=AsyncMock(return_value=CHAT_JSON)):
        response = client.post("/chatbot", json={"user_message": "police detained my brother"})

    assert response.status_code == 200
    body = response.json()
    assert body["lawyer_response"].startswith("You have the right")
    assert body["potential_charges"] == ["Wrongful confinement"]
    assert body["rights"] and body["next_steps"]


def test_chatbot_asks_gemini_for_structured_output():
    """JSON mode rather than parsing prose — a missing section should be a
    schema violation, not a silent rendering gap."""
    with patch.object(
        chatbot_mod, "generate_content", new=AsyncMock(return_value=CHAT_JSON)
    ) as mock_llm:
        client.post("/chatbot", json={"user_message": "hi"})

    assert mock_llm.await_args.kwargs["response_schema"] is genai_schemas.ChatModelReply
    assert "legal information assistant" in mock_llm.await_args.kwargs["system_instruction"]


def test_chatbot_sends_prior_turns_so_follow_ups_make_sense():
    with patch.object(
        chatbot_mod, "generate_content", new=AsyncMock(return_value=CHAT_JSON)
    ) as mock_llm:
        client.post(
            "/chatbot",
            json={
                "user_message": "what if they refuse?",
                "history": [
                    {"role": "user", "content": "can I get a copy of the FIR?"},
                    {"role": "bot", "content": "Yes, you are entitled to one."},
                ],
            },
        )

    contents = mock_llm.await_args[0][0]
    # The frontend says "bot"; Gemini expects "model".
    assert [c.role for c in contents] == ["user", "model", "user"]
    assert contents[-1].parts[0].text == "what if they refuse?"


def test_chatbot_strips_markdown_the_model_emits_anyway():
    messy = json.dumps(
        {
            "lawyer_response": "**You** have rights.",
            "potential_charges": [],
            "rights": ["- *Right* to counsel"],
            "next_steps": [],
        }
    )

    with patch.object(chatbot_mod, "generate_content", new=AsyncMock(return_value=messy)):
        body = client.post("/chatbot", json={"user_message": "hi"}).json()

    assert body["lawyer_response"] == "You have rights."
    assert body["rights"] == ["- Right to counsel"]


@pytest.mark.parametrize(
    "role,present,absent",
    [
        ("Advocate", "limitation, jurisdiction", "no legal training"),
        ("Individual seeking legal help", "no legal training", "is an advocate"),
        ("", "no legal training", "is an advocate"),
    ],
)
def test_chatbot_writes_for_the_profile_role(profile, role, present, absent):
    profile.return_value = {"role": role}
    with patch.object(
        chatbot_mod, "generate_content", new=AsyncMock(return_value=CHAT_JSON)
    ) as gen:
        assert client.post("/chatbot", json={"user_message": "hi"}).status_code == 200

    profile.assert_called_once_with("user123")  # from the token, not the request
    instruction = gen.await_args.kwargs["system_instruction"]
    assert present in instruction and absent not in instruction


@pytest.mark.parametrize("role", ["", *ROLES])
def test_chatbot_safety_rules_do_not_depend_on_the_role(role):
    instruction = chatbot_mod.system_instruction(role)
    for rule in ("Invent a section number", "Claim to be a lawyer", "Promise an outcome", "police on 112", "Tele-MANAS now on 14416"):
        assert rule in instruction


def test_chatbot_audiences_are_real_profile_roles():
    assert set(chatbot_mod.AUDIENCES) == set(rag_mod.AUDIENCES) <= set(ROLES)


def test_chatbot_empty_message_returns_400():
    response = client.post("/chatbot", json={"user_message": "   "})

    assert response.status_code == 400
    assert response.json() == {"detail": "No message provided"}


def test_chatbot_missing_message_returns_422():
    assert client.post("/chatbot", json={}).status_code == 422


def test_chatbot_malformed_model_output_returns_502_not_a_crash():
    with patch.object(
        chatbot_mod, "generate_content", new=AsyncMock(return_value="not json at all")
    ):
        response = client.post("/chatbot", json={"user_message": "hi"})

    assert response.status_code == 502
    assert response.json() == {"detail": "The assistant is unavailable right now."}


def test_chatbot_gemini_failure_returns_502():
    with patch.object(
        chatbot_mod, "generate_content", new=AsyncMock(side_effect=RuntimeError("quota"))
    ):
        response = client.post("/chatbot", json={"user_message": "hi"})

    assert response.status_code == 502


# --- POST /process_pdf/ ----------------------------------------------------

PDF = b"%PDF-1.4 fake"


def _reply(answer, sources=()):
    return genai_schemas.DocumentReply(answer=answer, sources=list(sources))


def _post_pdf(content=PDF, **form):
    return client.post(
        "/process_pdf/",
        data=form,
        files={"file": ("doc.pdf", content, "application/pdf")},
    )


def test_process_pdf_success_matches_old_main_shape():
    mock = AsyncMock(return_value=_reply("This is the answer."))
    with patch.object(genai_router, "answer_about_document", new=mock):
        response = _post_pdf(query="What does this contract say?")

    assert response.status_code == 200
    assert response.json() == {
        "answer": "This is the answer.",
        "sources": [],
        "written_for": None,
    }
    # The WHOLE document goes to the model, not a retrieved subset.
    mock.assert_awaited_once_with(PDF, "What does this contract say?", None, "ask", "")


def test_process_pdf_with_language_answers_in_that_language_under_both_keys():
    """Gemini writes the answer in the target language itself, replacing
    deep-translator. Both keys are kept so either reader keeps working."""
    mock = AsyncMock(return_value=_reply("उत्तर"))
    with patch.object(genai_router, "answer_about_document", new=mock):
        response = _post_pdf(query="q", translation_language="hi")

    assert response.status_code == 200
    assert response.json()["answer"] == response.json()["translated_answer"] == "उत्तर"
    mock.assert_awaited_once_with(PDF, "q", "hi", "ask", "")


def test_process_pdf_blank_language_means_english():
    mock = AsyncMock(return_value=_reply("answer"))
    with patch.object(genai_router, "answer_about_document", new=mock):
        response = _post_pdf(query="q", translation_language="")

    assert "translated_answer" not in response.json()
    mock.assert_awaited_once_with(PDF, "q", None, "ask", "")


def test_process_pdf_translate_needs_no_query():
    mock = AsyncMock(return_value=_reply("अनुवाद"))
    with patch.object(genai_router, "answer_about_document", new=mock):
        response = _post_pdf(task="translate", translation_language="hi")

    assert response.status_code == 200
    mock.assert_awaited_once_with(PDF, "", "hi", "translate", "")


def test_process_pdf_rejects_a_blank_question_or_unknown_task():
    with patch.object(genai_router, "answer_about_document", new=AsyncMock()) as mock:
        assert _post_pdf(query="  ").status_code == 400
        assert _post_pdf(query="q", task="shred").status_code == 400
    mock.assert_not_awaited()


def test_translation_is_not_told_to_simplify():
    """Sharing the plain-language instruction made "translations" that
    explained and reworded the document."""
    gen = AsyncMock(return_value="x")
    with patch.object(rag_mod, "generate_content", new=gen):
        asyncio.run(rag_mod.answer_about_document(PDF, "ignored question", "hi", "translate"))

    instruction = gen.call_args.kwargs["system_instruction"]
    assert "into Hindi" in instruction
    assert "everyday words" not in instruction
    assert "ignored question" not in str(gen.call_args.args)


def _gemini_returning(text, reason="STOP"):
    response = MagicMock(text=text)
    response.candidates = [MagicMock(finish_reason=rag_mod.types.FinishReason(reason))]
    gemini = MagicMock()
    gemini.aio.models.generate_content = AsyncMock(return_value=response)
    return patch.object(rag_mod, "get_client", return_value=gemini)


def test_a_translation_cut_off_by_the_token_limit_says_so():
    with _gemini_returning("First half", "MAX_TOKENS"):
        reply = asyncio.run(rag_mod.answer_about_document(PDF, "", "hi", "translate"))
    assert reply.answer.startswith("First half") and "NOT covered" in reply.answer

    with _gemini_returning("All of it"):
        reply = asyncio.run(rag_mod.answer_about_document(PDF, "", "hi", "translate"))
    assert reply.answer == "All of it"


@pytest.mark.parametrize(
    "raw,kept",
    [
        ('{"answer": "First \\"half\\"', 'First "half"'),
        ('{"answer": "First half\\', "First half"),
        ('{"answer": "First half\\u09', "First half"),
        ('{"answer": "All of it", "sources": [{"page": 1, "quo', "All of it"),
    ],
)
def test_an_answer_cut_off_mid_json_is_rescued(raw, kept):
    with _gemini_returning(raw, "MAX_TOKENS"):
        reply = asyncio.run(rag_mod.answer_about_document(PDF, "Summarize"))

    assert reply.answer.startswith(kept + "\n") and "NOT covered" in reply.answer
    assert reply.sources == []


@pytest.mark.parametrize(
    "role,written_for,plain",
    [("Advocate", "Advocate", False), ("Individual seeking legal help", None, True), ("", None, True)],
)
def test_the_answer_is_written_for_the_profile_role(profile, role, written_for, plain):
    profile.return_value = {"role": role}
    gen = AsyncMock(return_value='{"answer": "a", "sources": []}')
    with patch.object(rag_mod, "generate_content", new=gen):
        response = _post_pdf(query="q")

    profile.assert_called_once_with("user123")  # from the token, not the request
    assert response.json()["written_for"] == written_for
    instruction = gen.await_args.kwargs["system_instruction"]
    assert ("no legal training" in instruction) is plain
    assert "Never invent a section number" in instruction  # same rules for everyone


def test_every_audience_is_a_real_profile_role():
    assert set(rag_mod.AUDIENCES) <= set(ROLES)


@pytest.mark.parametrize(
    "code,status,words",
    [(429, 503, "usage limit"), (503, 503, "busy"), (500, 500, "Internal Server Error")],
)
def test_gemini_outages_are_explained(code, status, words):
    error = genai_router.genai_errors.APIError(code, {"error": {"message": "x"}})
    with patch.object(genai_router, "answer_about_document", new=AsyncMock(side_effect=error)):
        response = _post_pdf(query="q")

    assert response.status_code == status
    assert words in response.json()["detail"]


def test_a_failed_role_lookup_still_answers(profile):
    profile.side_effect = RuntimeError("Firestore is down")
    mock = AsyncMock(return_value=_reply("answer"))
    with patch.object(genai_router, "answer_about_document", new=mock):
        assert _post_pdf(query="q").status_code == 200
    mock.assert_awaited_once_with(PDF, "q", None, "ask", "")


def test_process_pdf_rejects_unknown_language():
    with patch.object(genai_router, "answer_about_document", new=AsyncMock()) as mock:
        response = _post_pdf(query="q", translation_language="xx")

    assert response.status_code == 400
    mock.assert_not_awaited()


def test_process_pdf_rejects_non_pdf_by_content_not_extension():
    with patch.object(genai_router, "answer_about_document", new=AsyncMock()) as mock:
        response = _post_pdf(content=b"PK\x03\x04 a docx renamed to .pdf", query="q")

    assert response.status_code == 400
    assert response.json() == {"detail": "Only PDF files are supported."}
    mock.assert_not_awaited()


def test_process_pdf_rejects_empty_file():
    response = _post_pdf(content=b"", query="q")
    assert response.status_code == 400


def test_process_pdf_rejects_oversize_file_with_413():
    big = PDF + b"0" * (genai_router.MAX_PDF_BYTES)
    with patch.object(genai_router, "answer_about_document", new=AsyncMock()) as mock:
        response = _post_pdf(content=big, query="q")

    assert response.status_code == 413
    mock.assert_not_awaited()


def test_process_pdf_unreadable_pdf_returns_422():
    from google.genai import errors

    err = errors.ClientError(400, {"error": {"code": 400, "message": "bad", "status": "INVALID_ARGUMENT"}})
    with patch.object(genai_router, "answer_about_document", new=AsyncMock(side_effect=err)):
        response = _post_pdf(query="q")

    assert response.status_code == 422


def test_process_pdf_unexpected_error_returns_500_detail_shape_like_old_main():
    with patch.object(
        genai_router, "answer_about_document", new=AsyncMock(side_effect=RuntimeError("boom"))
    ):
        response = _post_pdf(query="q")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal Server Error"}


def test_process_pdf_is_rate_limited():
    with patch.object(genai_router, "answer_about_document", new=AsyncMock(return_value=_reply("a"))):
        statuses = [_post_pdf(query="q").status_code for _ in range(guards.rate_limiter.max_requests + 1)]

    assert statuses[-1] == 429


# --- rag.answer_about_document (Gemini mocked) -----------------------------

def test_small_pdf_is_sent_inline_with_the_question():

    gen = AsyncMock(
        return_value=json.dumps({"answer": "## Summary\n**Rent** is 5000", "sources": []})
    )
    with patch.object(rag_mod, "generate_content", new=gen), patch.object(rag_mod, "_upload_pdf") as up:
        result = asyncio.run(rag_mod.answer_about_document(PDF, "Summarize", "mr"))

    up.assert_not_called()
    contents = gen.await_args.args[0]
    assert contents[0].inline_data.data == PDF
    assert contents[0].inline_data.mime_type == "application/pdf"
    assert contents[1] == "Summarize"
    assert "Marathi" in gen.await_args.kwargs["system_instruction"]
    assert result.answer == "Summary\nRent is 5000"  # Markdown stripped


def test_large_pdf_goes_through_files_api_and_is_deleted_afterwards():

    uploaded = MagicMock(uri="https://files/abc")
    uploaded.name = "files/abc"
    big = PDF + b"0" * rag_mod.INLINE_MAX_BYTES
    with patch.object(rag_mod, "_upload_pdf", new=AsyncMock(return_value=uploaded)), patch.object(
        rag_mod, "generate_content", new=AsyncMock(side_effect=RuntimeError("model down"))
    ), patch.object(rag_mod, "_delete_quietly", new=AsyncMock()) as delete:
        with pytest.raises(RuntimeError):
            asyncio.run(rag_mod.answer_about_document(big, "q"))

    # Deleted even when generation fails: a legal document shouldn't sit on
    # Google's side for 48h because the answer errored.
    delete.assert_awaited_once_with("files/abc")


# --- embeddings helpers (pure, no network) ---------------------------------

def test_normalize_makes_rows_unit_length():
    """Mandatory for correctness: MRL-truncated Gemini embeddings come back
    unnormalized (measured norm ~0.59 against the live API), and the
    similarity math assumes dot product == cosine."""
    raw = np.array([[3.0, 4.0], [1.0, 0.0]], dtype=np.float32)

    result = embeddings_mod.normalize(raw)

    np.testing.assert_allclose(np.linalg.norm(result, axis=1), [1.0, 1.0], rtol=1e-6)


def test_normalize_handles_zero_vector_without_dividing_by_zero():
    result = embeddings_mod.normalize(np.array([[0.0, 0.0]], dtype=np.float32))

    assert not np.isnan(result).any()


def test_top_k_returns_most_similar_rows_in_order():
    matrix = embeddings_mod.normalize(
        np.array([[1.0, 0.0], [0.9, 0.1], [0.0, 1.0]], dtype=np.float32)
    )
    query = np.array([1.0, 0.0], dtype=np.float32)

    assert embeddings_mod.top_k(query, matrix, 2) == [0, 1]


def test_top_k_handles_k_larger_than_corpus():
    matrix = embeddings_mod.normalize(np.array([[1.0, 0.0]], dtype=np.float32))

    assert embeddings_mod.top_k(np.array([1.0, 0.0], dtype=np.float32), matrix, 5) == [0]


def test_top_k_on_empty_matrix_returns_empty():
    empty = np.zeros((0, 2), dtype=np.float32)

    assert embeddings_mod.top_k(np.array([1.0, 0.0], dtype=np.float32), empty, 3) == []


def test_chatbot_steps_lose_the_models_own_numbers():
    from app.genai import chatbot
    from app.genai.schemas import ChatModelReply

    reply = ChatModelReply(
        fact_updates=[],
        lawyer_response="x",
        potential_charges=[],
        rights=[],
        next_steps=["1. Gather receipts", "2) Send a notice", "30 days is the limit"],
        follow_up_question="",
    )
    assert chatbot._clean(reply).next_steps == [
        "Gather receipts", "Send a notice", "30 days is the limit",
    ]
