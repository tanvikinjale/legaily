"""/chatbot with stream=true, from Gemini's chunks to the lines sent."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
from google.genai import types

from app.chats import service, usage
from app.core import guards
from app.genai import rag, router
from app.genai.schemas import ChatRequest
from app.main import app
from app.profile import service as profile_service

client = TestClient(app)
pytestmark = pytest.mark.usefixtures("signed_in")

REPLY = json.dumps(
    {
        "fact_updates": [{"kind": "event", "text": "Brother detained", "quote": "detained my brother"}],
        "lawyer_response": "वे कारण बताएँ। See Section 47 of the BNSS.",
        "rights": ["To a lawyer", "To be told why"],
        "next_steps": ["1. Ask for the memo"],
    },
    ensure_ascii=False,
)


def chunk(text, finish=None):
    content = types.Content(role="model", parts=[types.Part(text=text)])
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=content, finish_reason=finish)],
        usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=5),
    )


@pytest.fixture(autouse=True)
def gemini():
    """Set `.chunks` to what Gemini sends; an exception in it is raised."""
    guards.rate_limiter.reset()
    state = SimpleNamespace(chunks=[chunk(REPLY[i : i + 7]) for i in range(0, len(REPLY), 7)])

    async def stream(**_):
        for item in state.chunks:
            if isinstance(item, Exception):
                raise item
            yield item

    sdk = MagicMock()
    sdk.aio.models.generate_content_stream = AsyncMock(side_effect=lambda **kw: stream(**kw))
    with patch.object(profile_service, "get_profile", return_value={"role": ""}), patch.object(
        rag, "get_client", return_value=sdk
    ):
        yield state


def ask(**extra):
    body = {"user_message": "The police detained my brother", "stream": True, **extra}
    return client.post("/chatbot", json=body)


def events(response):
    return [json.loads(line) for line in response.text.splitlines()]


def test_drafts_grow_into_the_same_reply_as_without_streaming():
    response = ask()
    assert response.headers["content-type"].startswith("application/x-ndjson")
    *drafts, reply = events(response)
    assert len(drafts) > 5 and {d["type"] for d in drafts} == {"draft"}
    assert reply["type"] == "reply"
    assert reply["next_steps"] == ["Ask for the memo"]
    assert [s["number"] for s in reply["sections"]] == ["47"]
    for draft in drafts:
        assert draft["lawyer_response"] and reply["lawyer_response"].startswith(draft["lawyer_response"])
        # Not checked yet, so not shown as if they were.
        assert "fact_updates" not in draft and "facts" not in draft and "sections" not in draft


def test_a_failure_halfway_ends_with_an_error_and_returns_the_message(gemini):
    busy = genai_errors.APIError(503, {"error": {"message": "overloaded"}})
    gemini.chunks = [*gemini.chunks[:30], busy]
    with patch.object(usage, "take", AsyncMock(return_value=4)), patch.object(
        usage, "give_back", AsyncMock()
    ) as give_back:
        last = events(ask())[-1]
    assert (last["type"], last["status"]) == ("error", 503) and "busy" in last["detail"]
    give_back.assert_awaited_once()


def test_a_reply_cut_off_by_the_token_limit_is_an_error(gemini):
    gemini.chunks = gemini.chunks[:30]
    assert events(ask())[-1]["status"] == 502


def test_refusals_before_the_answer_are_ordinary_errors():
    assert ask(user_message=" ").status_code == 400
    with patch.object(usage, "take", AsyncMock(side_effect=usage.DailyLimitReached)):
        assert ask().status_code == 429


def test_the_answer_is_saved_even_if_the_page_is_closed():
    async def leave_early():
        payload = ChatRequest(user_message="The police detained my brother", save=True, stream=True)
        response = await router.chat(payload, user_id="user123")
        await anext(response.body_iterator)
        await response.body_iterator.aclose()
        await asyncio.gather(*router._answering)

    with patch.object(service, "find_chat", return_value=None), patch.object(
        service, "save_exchange", return_value=True
    ) as save:
        asyncio.run(leave_early())
    assert save.call_args.args[4].rights == ["To a lawyer", "To be told why"]


def test_the_trace_gets_the_whole_response(gemini):
    gemini.chunks = [chunk("Hel"), chunk("lo", types.FinishReason.STOP)]
    seen = []
    with patch.object(rag.tracing, "gemini_call") as call:
        assert asyncio.run(rag.generate_content("Hi", on_text=seen.append)) == "Hello"
    response = call.return_value.__enter__.return_value.response
    assert response.text == "Hello" and response.usage_metadata.prompt_token_count == 5
    assert response.candidates[0].finish_reason == types.FinishReason.STOP
    assert seen == ["Hel", "Hello"]
