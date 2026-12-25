"""The chatbot's daily limit per user (app/chats/usage.py)."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.chats import service, usage
from app.core import guards
from app.core.config import settings
from app.genai import chatbot
from app.main import app
from app.profile import service as profile_service

client = TestClient(app)
pytestmark = pytest.mark.usefixtures("signed_in")


@pytest.fixture
def counts(monkeypatch):
    """The chat_usage collection, as a dict by user id."""
    data = {}

    def document(user_id):
        snapshot = lambda transaction: SimpleNamespace(to_dict=lambda: data.get(user_id))
        return SimpleNamespace(id=user_id, get=snapshot)

    fake = SimpleNamespace(
        collection=lambda name: SimpleNamespace(document=document),
        transaction=lambda: SimpleNamespace(set=lambda doc, value: data.__setitem__(doc.id, value)),
    )
    monkeypatch.setattr(settings, "chatbot_daily_messages", 2)
    monkeypatch.setattr(usage, "get_firestore_client", lambda: fake)
    monkeypatch.setattr(usage.firestore, "transactional", lambda function: function)
    return data


@pytest.fixture(autouse=True)
def gemini():
    guards.rate_limiter.reset()
    reply = json.dumps({"lawyer_response": "Yes."})
    with patch.object(profile_service, "get_profile", return_value={"role": ""}), patch.object(
        chatbot, "generate_content", new=AsyncMock(return_value=reply)
    ) as mock:
        yield mock


def send(**extra):
    return client.post("/chatbot", json={"user_message": "Can he?", **extra})


def test_messages_are_counted_until_the_limit(counts, gemini):
    assert [send().json()["messages_left"] for _ in range(2)] == [1, 0]
    refused = send()
    assert refused.status_code == 429
    # Shown instead of an answer, so it has to say where to get help.
    assert "112" in refused.json()["detail"] and "14416" in refused.json()["detail"]
    assert gemini.await_count == 2


def test_the_limit_is_per_user_and_starts_again_the_next_day(counts):
    counts["someone-else"] = {"day": usage.today(), "count": 2}
    counts["user123"] = {"day": "2020-01-01", "count": 2}
    assert send().json()["messages_left"] == 1


def test_a_message_that_got_no_answer_does_not_count(counts, gemini):
    gemini.side_effect = RuntimeError("down")
    assert send().status_code == 502
    assert counts["user123"]["count"] == 0


def test_a_resent_message_that_was_already_answered_does_not_count(counts):
    stored = {
        "facts": [],
        "messages": [
            {"id": "11111111-1111-4111-8111-111111111111", "role": "user", "content": "Can he?"},
            {"id": "r", "role": "bot", "content": "Yes."},
        ],
    }
    with patch.object(service, "find_chat", return_value=stored):
        assert send(save=True, message_id=stored["messages"][0]["id"]).status_code == 200
    assert counts == {}


def test_a_message_goes_through_if_the_count_cannot_be_reached(counts, monkeypatch):
    monkeypatch.setattr(usage, "get_firestore_client", lambda: 1 / 0)
    response = send()
    assert response.status_code == 200 and response.json()["messages_left"] is None


def test_the_limit_can_be_turned_off(counts, monkeypatch):
    monkeypatch.setattr(settings, "chatbot_daily_messages", -1)
    assert send().json()["messages_left"] is None and counts == {}
