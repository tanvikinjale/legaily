"""Shared fixtures."""
import pytest

from app.core.config import settings
from app.auth.dependencies import get_current_user
from app.main import app


@pytest.fixture(autouse=True)
def no_langsmith(monkeypatch):
    """A real key in .env must not send test runs to LangSmith."""
    monkeypatch.setattr(settings, "langsmith_api_key", "")


@pytest.fixture(autouse=True)
def no_daily_limit(monkeypatch):
    """The count lives in Firestore. tests/test_chat_usage.py turns it on."""
    monkeypatch.setattr(settings, "chatbot_daily_messages", -1)


@pytest.fixture
def signed_in():
    """Act as a verified user. Tests that don't ask for this fixture go
    through the real token check."""
    app.dependency_overrides[get_current_user] = lambda: {
        "uid": "user123",
        "email": "user@example.com",
        "emailVerified": False,
    }
    yield
    app.dependency_overrides.pop(get_current_user, None)
