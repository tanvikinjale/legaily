"""The bot looking up judgments by itself (`case_search`)."""
import json
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.chats import service
from app.core import guards
from app.genai import chatbot
from app.genai.schemas import CaseSearch, ChatTurn, Judgment
from app.main import app
from app.profile import service as profile_service

client = TestClient(app)
pytestmark = pytest.mark.usefixtures("signed_in")

ASKS = json.dumps({"case_search": {"query": "bail economic offences", "supreme_court_only": True}})
ANSWER = {"style": "quick", "lawyer_response": "These look relevant.", "judgments": [2, 2, 9, 1]}
CASES = [
    {"case_id": str(n), "case_title": f"Case {n}", "court": "Supreme Court of India", "date": "2019-09-05",
     "description": "the Solicitor General submitted", "url": "https://x", "source": "indiankanoon"}
    for n in (1, 2, 3)
]


@pytest.fixture(autouse=True)
def mocks():
    guards.rate_limiter.reset()
    with patch.object(profile_service, "get_profile", return_value={"role": ""}), patch.object(
        chatbot, "generate_content", new=AsyncMock(side_effect=[ASKS, json.dumps(ANSWER)])
    ) as gemini, patch.object(
        chatbot, "search_cases", new=AsyncMock(return_value=(CASES, 78))
    ) as search:
        yield gemini, search


def ask(**extra):
    return client.post("/chatbot", json={"user_message": "Any judgments on this?", **extra})


def test_an_ordinary_question_does_not_search(mocks):
    gemini, search = mocks
    gemini.side_effect = [json.dumps({"lawyer_response": "An FIR is a police report."})]
    assert ask().json()["judgments"] == []
    search.assert_not_awaited()
    assert gemini.await_count == 1


def test_the_results_go_to_gemini_and_its_choice_is_shown(mocks):
    gemini, search = mocks
    body = ask().json()
    assert [j["case_title"] for j in body["judgments"]] == ["Case 2", "Case 1"]
    assert body["searched_for"] == "bail economic offences"
    assert search.await_args.kwargs == {"doctypes": "supremecourt"}
    prompt = gemini.await_args.args[0][-1].parts[-1].text
    assert "[3] Case 3" in prompt and "NEVER what the court held" in prompt
    assert "case_search" not in gemini.await_args.kwargs["response_schema"].model_fields


def test_a_failed_search_still_gets_an_answer(mocks):
    gemini, search = mocks
    search.side_effect = RuntimeError("down")
    body = ask().json()
    assert body["lawyer_response"] and body["judgments"] == []
    assert "did not work" in gemini.await_args.args[0][-1].parts[-1].text


def test_results_are_shown_even_if_gemini_fails_afterwards(mocks):
    mocks[0].side_effect = [ASKS, RuntimeError("quota")]
    response = ask()
    assert response.status_code == 200 and len(response.json()["judgments"]) == 3


def test_the_page_is_told_about_the_search():
    events = [json.loads(line) for line in ask(stream=True).text.splitlines()]
    assert events[0] == {"type": "searching", "query": "bail economic offences"}
    assert events[-1]["type"] == "reply" and events[-1]["judgments"]


def test_judgments_are_saved_with_the_chat():
    with patch.object(service, "find_chat", return_value=None), patch.object(
        service, "save_exchange", return_value=True
    ) as save:
        ask(save=True)
    assert save.call_args.args[4].judgments[0].case_id == "2"


def test_an_unfinished_request_for_a_search_is_never_shown_as_an_answer():
    assert chatbot._draft('{"case_search": {"query": "bail"}, "lawyer_response": "Let me') is None
    assert chatbot._draft('{"style": "qui') is None


def test_recognisable_personal_details_are_not_sent_out():
    search = CaseSearch(query="cheating 9876543210 a@b.com 2,00,000 doctypes:x section 420")
    assert chatbot._search_words(search) == "cheating doctypes x section 420"


def test_a_follow_up_can_refer_to_a_judgment_by_number():
    turn = ChatTurn(role="bot", content="See these.", judgments=[Judgment.model_validate(c) for c in CASES])
    assert "2. Case 2 (Supreme Court of India)" in chatbot._turn_text(turn)
