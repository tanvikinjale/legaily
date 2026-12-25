"""Tests for the cost guards — per-IP rate limiting and the daily cap on
billed Indian Kanoon calls.

The unit tests below drive RateLimiter/DailyBudget with injected clocks, so
nothing here sleeps. The integration tests drive the real routes with the
process-wide guards temporarily reconfigured.
"""
import asyncio
from datetime import date
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.cases import service as cases_service
from app.core import guards
from app.core.limits import DailyBudget, RateLimiter
from app.genai import kanoon as kanoon_mod
from app.main import app

client = TestClient(app)
pytestmark = pytest.mark.usefixtures("signed_in")


@pytest.fixture(autouse=True)
def _reset_guards():
    guards.rate_limiter.reset()
    guards.kanoon_budget.reset()
    kanoon_mod._cache.clear()
    kanoon_mod._doc_cache.clear()
    cases_service._explain_cache.clear()
    yield
    guards.rate_limiter.reset()
    guards.kanoon_budget.reset()


# --- RateLimiter -----------------------------------------------------------

class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_rate_limiter_allows_up_to_the_limit():
    limiter = RateLimiter(max_requests=3, window_seconds=60, clock=FakeClock())

    assert [limiter.check("ip") for _ in range(3)] == [None, None, None]


def test_rate_limiter_blocks_past_the_limit_and_reports_retry_after():
    clock = FakeClock()
    limiter = RateLimiter(max_requests=2, window_seconds=60, clock=clock)
    limiter.check("ip")
    clock.now += 10

    limiter.check("ip")
    retry_after = limiter.check("ip")

    # The first hit was 10s ago, so a slot frees up 50s from now.
    assert retry_after == pytest.approx(50.0)


def test_rate_limiter_window_slides():
    clock = FakeClock()
    limiter = RateLimiter(max_requests=1, window_seconds=60, clock=clock)
    limiter.check("ip")

    assert limiter.check("ip") is not None
    clock.now += 61
    assert limiter.check("ip") is None


def test_rate_limiter_buckets_are_per_caller():
    limiter = RateLimiter(max_requests=1, window_seconds=60, clock=FakeClock())
    limiter.check("ip-a")

    assert limiter.check("ip-b") is None


def test_rate_limiter_evicts_old_keys_so_it_cannot_be_a_memory_sink():
    """An unbounded dict keyed by client IP is itself an exhaustion vector."""
    limiter = RateLimiter(max_requests=5, window_seconds=60, max_keys=10, clock=FakeClock())

    for i in range(50):
        limiter.check(f"ip-{i}")

    assert len(limiter._hits) <= 10


def test_rate_limiter_disabled_when_max_requests_is_zero():
    limiter = RateLimiter(max_requests=0, window_seconds=60, clock=FakeClock())

    assert all(limiter.check("ip") is None for _ in range(100))


# --- DailyBudget -----------------------------------------------------------

def test_daily_budget_allows_up_to_the_cap_then_refuses():
    budget = DailyBudget(limit=3, today=lambda: date(2026, 8, 9))

    assert [budget.try_spend() for _ in range(4)] == [True, True, True, False]
    assert budget.remaining == 0


def test_daily_budget_resets_on_a_new_utc_day():
    day = {"value": date(2026, 8, 9)}
    budget = DailyBudget(limit=1, today=lambda: day["value"])
    budget.try_spend()

    assert budget.try_spend() is False
    day["value"] = date(2026, 8, 10)
    assert budget.try_spend() is True


def test_daily_budget_can_be_disabled():
    budget = DailyBudget(limit=-1, today=lambda: date(2026, 8, 9))

    assert all(budget.try_spend() for _ in range(1000))


def test_daily_budget_rejects_a_spend_that_would_exceed_the_cap():
    budget = DailyBudget(limit=5, today=lambda: date(2026, 8, 9))
    budget.try_spend(4)

    assert budget.try_spend(2) is False
    assert budget.spent == 4


# --- Budget enforcement at the billed call site ----------------------------

def _fake_client(payload):
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = payload
    response.text = str(payload)
    fake = MagicMock()
    fake.post = AsyncMock(return_value=response)
    return fake


def test_budget_is_charged_per_outbound_call():
    fake = _fake_client({"docs": [], "found": "1 - 0 of 0"})
    guards.kanoon_budget.limit = 10

    with patch.object(kanoon_mod, "_client", fake):
        asyncio.run(kanoon_mod.search("one"))
        asyncio.run(kanoon_mod.search("two"))

    assert guards.kanoon_budget.spent == 2


def test_cached_responses_do_not_consume_budget():
    """The whole point of charging inside _request: a cache hit is free, so
    it must not eat into the day's allowance."""
    fake = _fake_client({"docs": [], "found": "1 - 0 of 0"})
    guards.kanoon_budget.limit = 10

    with patch.object(kanoon_mod, "_client", fake):
        asyncio.run(kanoon_mod.search("same query"))
        asyncio.run(kanoon_mod.search("same query"))
        asyncio.run(kanoon_mod.search("same query"))

    fake.post.assert_awaited_once()
    assert guards.kanoon_budget.spent == 1


def test_exhausted_budget_makes_no_request_at_all():
    fake = _fake_client({"docs": []})
    guards.kanoon_budget.limit = 0

    with patch.object(kanoon_mod, "_client", fake), pytest.raises(kanoon_mod.KanoonBudgetError):
        asyncio.run(kanoon_mod.search("anything"))

    fake.post.assert_not_awaited()


def test_budget_error_is_a_kanoon_error_so_search_still_degrades():
    """Subclassing matters: every existing `except KanoonError` keeps
    working, so a spent cap falls back to local search rather than 500ing."""
    assert issubclass(kanoon_mod.KanoonBudgetError, kanoon_mod.KanoonError)


# --- Route behaviour -------------------------------------------------------

def test_ask_falls_back_to_local_search_when_the_daily_cap_is_spent():
    guards.kanoon_budget.limit = 0
    local = [{"case_title": "Local case", "source": "local"}]

    with patch.object(kanoon_mod, "is_configured", return_value=True), patch(
        "app.genai.case_search.search_local_cases", new=AsyncMock(return_value=local)
    ):
        response = client.post("/ask", json={"query": "bail"})

    assert response.status_code == 200
    assert response.json()["cases"] == local


def test_judgment_lookup_says_the_cap_was_hit_rather_than_upstream_failed():
    """There's no local fallback for full judgment text, so this surfaces —
    and 'try again' would be wrong advice."""
    guards.kanoon_budget.limit = 0

    with patch.object(kanoon_mod, "is_configured", return_value=True), patch.object(
        kanoon_mod, "_client", _fake_client({})
    ):
        response = client.get("/api/cases/1735402")

    assert response.status_code == 503
    assert "usage limit" in response.json()["error"]


def test_ask_rate_limits_and_returns_retry_after():
    guards.rate_limiter.max_requests = 3

    with patch("app.genai.router.search_cases", new=AsyncMock(return_value=([], 0))):
        codes = [client.post("/ask", json={"query": "bail"}).status_code for _ in range(4)]
        limited = client.post("/ask", json={"query": "bail"})

    guards.rate_limiter.max_requests = 20
    assert codes == [200, 200, 200, 429]
    # /ask keeps FastAPI's {"detail": ...} convention.
    assert "detail" in limited.json()
    assert int(limited.headers["Retry-After"]) >= 1


def test_case_routes_rate_limit_with_the_api_error_shape():
    """/api/* answers with {"error": ...}; the limiter must not break that."""
    guards.rate_limiter.max_requests = 2

    full_case = {
        "case_id": "1",
        "case_title": "A vs B",
        "court": "Supreme Court of India",
        "date": "2024-01-01",
        "text": "Judgment text.",
        "url": "https://indiankanoon.org/doc/1/",
        "cites": [],
        "cited_by": [],
        "num_cites": 0,
        "num_cited_by": 0,
        "source": "indiankanoon",
    }

    with patch.object(kanoon_mod, "is_configured", return_value=True), patch.object(
        cases_service.kanoon, "fetch_doc", new=AsyncMock(return_value=full_case)
    ):
        for _ in range(2):
            client.get("/api/cases/1")
        limited = client.get("/api/cases/1")

    guards.rate_limiter.max_requests = 20
    assert limited.status_code == 429
    assert "error" in limited.json()
    assert "Retry-After" in limited.headers


def test_saved_cases_are_not_rate_limited_into_uselessness():
    """Only the billed routes carry the limiter — reading your own saved
    list costs nothing and shouldn't be throttled alongside searches."""
    guards.rate_limiter.max_requests = 1
    firestore = MagicMock()
    firestore.collection.return_value.document.return_value.collection.return_value.stream.return_value = []

    with patch.object(cases_service, "get_firestore_client", return_value=firestore):
        codes = [
            client.get("/api/cases/saved").status_code
            for _ in range(5)
        ]

    guards.rate_limiter.max_requests = 20
    assert codes == [200] * 5
