"""LangSmith traces: what is sent, and above all what isn't."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from google.genai import types

from app.core import tracing
from app.core.config import settings
from app.genai import rag

SECRET = "my landlord Ramesh beat me"


def _response():
    return SimpleNamespace(
        text=f"Reply about {SECRET}",
        candidates=[SimpleNamespace(finish_reason=types.FinishReason.STOP)],
        usage_metadata=SimpleNamespace(
            prompt_token_count=100, candidates_token_count=20, thoughts_token_count=5
        ),
    )


@pytest.fixture
def sent(monkeypatch):
    """Turn tracing on and collect what would go to LangSmith."""
    monkeypatch.setattr(settings, "langsmith_api_key", "test-key")
    client = MagicMock()
    # RunTree validates its client's type.
    client.__class__ = tracing.Client
    monkeypatch.setattr(tracing, "_client", lambda: client)
    return client.create_run


def _ask(contents=SECRET, **gemini):
    client = MagicMock()
    client.aio.models.generate_content = AsyncMock(**(gemini or {"return_value": _response()}))
    with patch.object(rag, "get_client", return_value=client):
        return asyncio.run(
            rag.generate_content(contents, system_instruction="Be careful", feature="chatbot")
        )


def _everything(create_run) -> str:
    return json.dumps([c.kwargs for c in create_run.call_args_list], default=str)


def test_app_calls_send_measurements_but_no_text(sent):
    assert SECRET in _ask()

    run = sent.call_args.kwargs
    assert run["name"] == "chatbot"
    assert run["end_time"] >= run["start_time"]
    metadata = run["extra"]["metadata"]
    assert metadata["ls_model_name"] == settings.gemini_model
    assert metadata["finish_reason"] == "STOP"
    assert metadata["usage_metadata"]["total_tokens"] == 125
    assert run["inputs"] == {} and run["outputs"] == {}
    assert SECRET not in _everything(sent) and "Be careful" not in _everything(sent)


def test_traces_go_to_the_agent(sent, monkeypatch):
    monkeypatch.setattr(settings, "langsmith_agent_id", "legaily")
    monkeypatch.setattr(settings, "langsmith_agent_environment", "local")
    _ask()
    run = sent.call_args.kwargs
    assert run["address"] == {"kind": "AGENT", "id": "legaily", "environment": "LOCAL"}
    assert not run.get("session_name")


def test_scores_name_the_agent_their_trace_went_to(sent, monkeypatch):
    monkeypatch.setattr(settings, "langsmith_agent_id", "legaily")
    monkeypatch.setattr(settings, "langsmith_agent_environment", "local")
    tracing.score("run-1", True, "")
    call = tracing._client().create_feedback.call_args
    assert call.args == ("run-1",) and call.kwargs["score"] is True
    assert call.kwargs["address"] == {"kind": "AGENT", "id": "legaily", "environment": "LOCAL"}


def test_only_saved_chats_are_grouped(sent):
    with tracing.thread("chat-1"):
        _ask()
    assert sent.call_args.kwargs["extra"]["metadata"]["thread_id"] == "chat-1"
    with tracing.thread(None):
        _ask()
    assert "thread_id" not in sent.call_args.kwargs["extra"]["metadata"]


def test_errors_send_their_type_but_not_their_message(sent):
    with pytest.raises(ValueError):
        _ask(side_effect=ValueError(SECRET))
    assert sent.call_args.kwargs["error"] == "ValueError"
    assert SECRET not in _everything(sent)


def test_test_questions_send_the_text_but_never_files(sent):
    turn = types.Content(role="model", parts=[types.Part(text="Earlier reply")])
    pdf = types.Part.from_bytes(data=b"%PDF-private", mime_type="application/pdf")
    with tracing.test_question(test_run="r1", question="q1") as question:
        _ask([turn, pdf, SECRET])

    run = sent.call_args.kwargs
    assert run["extra"]["metadata"]["question"] == "q1"
    assert [(m["role"], m["content"]) for m in run["inputs"]["messages"]] == [
        ("system", "Be careful"),
        ("assistant", "Earlier reply"),
        ("user", "[file, not sent]"),
        ("user", SECRET),
    ]
    assert question.run_id == str(run["id"])

    _ask()  # Outside the block, back to no text.
    assert sent.call_args.kwargs["inputs"] == {}


def test_a_langsmith_failure_does_not_reach_the_user(sent):
    sent.side_effect = RuntimeError("LangSmith is down")
    assert SECRET in _ask()


@pytest.mark.parametrize("off", [{"langsmith_api_key": ""}, {"langsmith_tracing": False}])
def test_off_sends_nothing(sent, monkeypatch, off):
    for name, value in off.items():
        monkeypatch.setattr(settings, name, value)
    _ask()
    sent.assert_not_called()
