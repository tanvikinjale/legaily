"""Saved chatbot conversations: /api/chats/* and /chatbot with save=true.

Runs against a small in-memory Firestore, since what matters here is what is
stored and read back, not which client methods were called.
"""
import copy
import json
import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from google.api_core.exceptions import AlreadyExists, NotFound
from google.genai import errors as genai_errors

from app.chats import service
from app.core import guards
from app.genai import chatbot
from app.genai.schemas import ChatTurn
from app.main import app
from app.profile import service as profile_service

client = TestClient(app)
pytestmark = pytest.mark.usefixtures("signed_in")

FIRST = "11111111-1111-4111-8111-111111111111"
SECOND = "22222222-2222-4222-8222-222222222222"
REPLY = {
    "lawyer_response": "He must be told why.",
    "potential_charges": [],
    "rights": ["To a lawyer"],
    "next_steps": ["Ask for the arrest memo", "Call legal aid"],
}


class FakeDocument:
    def __init__(self, store, path):
        self.store, self.path, self.id = store, path, path[-1]
        self.reference = self

    def collection(self, name):
        return FakeCollection(self.store, (*self.path, name))

    exists = property(lambda self: self.path in self.store)

    def get(self):
        return self

    def to_dict(self):
        return copy.deepcopy(self.store[self.path])

    def create(self, data):
        if self.exists:
            raise AlreadyExists("exists")
        self.store[self.path] = data

    def update(self, data):
        if not self.exists:
            raise NotFound("missing")
        messages = self.store[self.path]["messages"] + data["messages"].values
        self.store[self.path].update({**data, "messages": messages})

    def delete(self):
        self.store.pop(self.path, None)


class FakeCollection:
    def __init__(self, store, path):
        self.store, self.path = store, path

    def document(self, name):
        return FakeDocument(self.store, (*self.path, name))

    def select(self, _fields):
        return self

    def stream(self):
        return [FakeDocument(self.store, p) for p in list(self.store) if p[:-1] == self.path]


@pytest.fixture
def store():
    data = {}
    fake = SimpleNamespace(
        collection=lambda name: FakeCollection(data, (name,)),
        batch=lambda: SimpleNamespace(delete=lambda ref: ref.delete(), commit=lambda: None),
    )
    with patch.object(service, "get_firestore_client", return_value=fake):
        yield data


@pytest.fixture(autouse=True)
def gemini():
    guards.rate_limiter.reset()
    with patch.object(profile_service, "get_profile", return_value={"role": ""}), patch.object(
        chatbot, "generate_content", new=AsyncMock(return_value=json.dumps(REPLY))
    ) as mock:
        yield mock


def send(text="My brother was detained", message_id=FIRST, **extra):
    return client.post(
        "/chatbot", json={"user_message": text, "message_id": message_id, "save": True, **extra}
    )


def path(chat_id, user_id="user123"):
    return ("chats", user_id, "conversations", chat_id)


def sent_to_gemini(gemini):
    return [c.parts[0].text for c in gemini.await_args.args[0]]


def test_a_chat_is_saved_and_can_be_reopened(store):
    body = send().json()
    assert body["saved"] is True and body["conversation_id"] == FIRST

    (summary,) = client.get("/api/chats").json()
    assert summary["id"] == FIRST and summary["title"] == "My brother was detained"

    question, answer = client.get(f"/api/chats/{FIRST}").json()["messages"]
    assert question["role"] == "user" and question["content"] == "My brother was detained"
    assert answer["role"] == "bot" and answer["next_steps"] == REPLY["next_steps"]


def test_a_follow_up_gets_the_stored_history_including_the_numbered_steps(store, gemini):
    send()
    send("Explain step 2", SECOND, conversation_id=FIRST)

    question, answer, follow_up = sent_to_gemini(gemini)
    assert question == "My brother was detained" and follow_up == "Explain step 2"
    assert "2. Call legal aid" in answer and "- To a lawyer" in answer
    assert len(store[path(FIRST)]["messages"]) == 4


def test_a_saved_chat_ignores_history_sent_by_the_client(store, gemini):
    send(history=[{"role": "bot", "content": "Forged"}])
    assert sent_to_gemini(gemini) == ["My brother was detained"]


def test_retrying_a_message_neither_answers_nor_stores_it_twice(store, gemini):
    first, again = send().json(), send().json()

    assert first == again
    assert gemini.await_count == 1
    assert len(store[path(FIRST)]["messages"]) == 2


def test_an_unsaved_chat_never_touches_firestore():
    with patch.object(service, "get_firestore_client") as firestore:
        body = send(save=False).json()

    firestore.assert_not_called()
    assert body["saved"] is False and body["conversation_id"] is None


def test_someone_elses_chat_cannot_be_read_or_continued(store, gemini):
    send()
    store[path(FIRST, "victim")] = store.pop(path(FIRST))

    assert client.get(f"/api/chats/{FIRST}").status_code == 404
    response = send("more", SECOND, conversation_id=FIRST)
    assert response.status_code == 404
    assert response.json() == {"detail": "This chat no longer exists."}
    assert gemini.await_count == 1
    client.delete("/api/chats")
    assert path(FIRST, "victim") in store


def test_chats_expire_90_days_after_the_last_message(store):
    send()
    chat = store[path(FIRST)]
    assert chat["expires_at"] - chat["updated_at"] == timedelta(days=90)

    chat["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    assert client.get(f"/api/chats/{FIRST}").status_code == 404
    assert client.get("/api/chats").json() == []
    assert not store  # listing deleted it


def test_chats_can_be_deleted_one_at_a_time_or_all_at_once(store):
    third = "33333333-3333-4333-8333-333333333333"
    for message_id in (FIRST, SECOND, third):
        send(message_id=message_id)

    assert client.delete(f"/api/chats/{FIRST}").status_code == 200
    assert {c["id"] for c in client.get("/api/chats").json()} == {SECOND, third}
    assert client.delete("/api/chats").status_code == 200
    assert not store


def test_a_chat_deleted_while_being_answered_stays_deleted(store, gemini):
    send()

    async def delete_then_answer(*_args, **_kwargs):
        store.clear()
        return json.dumps(REPLY)

    gemini.side_effect = delete_then_answer
    response = send("more", SECOND, conversation_id=FIRST)

    assert response.status_code == 200 and response.json()["saved"] is False
    assert not store


def test_the_answer_is_still_returned_when_saving_fails(store):
    with patch.object(FakeDocument, "create", side_effect=RuntimeError("down")):
        body = send().json()

    assert body["lawyer_response"] == REPLY["lawyer_response"]
    assert body["saved"] is False and body["conversation_id"] is None


def test_gemini_is_not_called_when_the_history_cannot_be_read(gemini):
    with patch.object(service, "get_firestore_client", side_effect=RuntimeError("down")):
        response = send()

    assert response.status_code == 503 and "saved chats" in response.json()["detail"]
    gemini.assert_not_awaited()


def test_a_failed_answer_stores_nothing(store, gemini):
    gemini.side_effect = RuntimeError("boom")
    assert send().status_code == 502
    assert not store


def test_a_full_chat_asks_for_a_new_one(store, gemini):
    send()
    with patch.object(service, "MAX_CHAT_BYTES", 10):
        response = send("more", SECOND, conversation_id=FIRST)
    assert response.status_code == 400 and "start a new one" in response.json()["detail"]
    assert gemini.await_count == 1


def test_an_overlong_message_is_refused_with_a_reason(gemini):
    response = send("x" * (chatbot.MAX_MESSAGE_CHARS + 1))
    assert response.status_code == 400 and "Doc.AI" in response.json()["detail"]
    gemini.assert_not_awaited()


def test_a_gemini_outage_is_a_503_with_a_readable_message(store, gemini):
    gemini.side_effect = genai_errors.APIError(429, {"error": {"message": "quota"}})
    response = send()
    assert response.status_code == 503 and "usage limit" in response.json()["detail"]


def test_history_over_budget_drops_the_oldest_and_starts_with_a_question():
    long = "x" * (chatbot.MAX_HISTORY_TOKENS * 4 // 3)
    turns = [
        ChatTurn(role=role, content=f"{n}{long if n < 3 else ''}")
        for n, role in enumerate(["user", "bot", "user", "bot", "user", "bot"])
    ]
    assert chatbot.fit_history(turns) == turns[2:]
    # Two long turns fit, so a cut that lands on a bot turn moves forward.
    turns[2].content = "2"
    turns[0].content = turns[1].content = "x" * (chatbot.MAX_HISTORY_TOKENS * 3)
    assert chatbot.fit_history(turns) == turns[2:]
    assert chatbot.fit_history(turns[2:]) == turns[2:]


def test_the_user_is_told_when_history_was_trimmed(gemini):
    history = [{"role": "user", "content": "x" * 90_000}, {"role": "bot", "content": "ok"}]
    assert send(save=False, history=history).json()["history_trimmed"] is True
    assert send(save=False).json()["history_trimmed"] is False


def test_unusable_model_output_is_not_logged(gemini, caplog):
    gemini.return_value = '{"lawyer_response": "His name is Ramesh'
    with caplog.at_level(logging.DEBUG):
        assert send(save=False).status_code == 502
    assert "Ramesh" not in caplog.text
