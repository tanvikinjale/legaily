"""Rate limiting and a daily spend cap for billed upstream calls.

Two different guards protecting against two different things:

  * RateLimiter — per-IP request volume. Stops one caller hammering the
    endpoints. Applied at the ROUTE, so it counts requests whether or not
    they end up costing anything.
  * DailyBudget — actual money. Applied at kanoon._request, the single
    place an outbound billed call is made, so cache hits and local-fallback
    responses never consume budget.

Both are IN-PROCESS, which has two consequences worth stating plainly
rather than discovering later:
  * With multiple uvicorn workers each worker keeps its own counters, so
    the effective ceiling is (cap x workers). This app runs single-process,
    but that stops being true the moment --workers is added.
  * A restart resets both. A crash-loop would therefore reset the daily
    budget repeatedly.
Making these durable and shared means a Redis or Firestore counter, and a
round-trip on every search. Deliberately not done — the in-process version
bounds the realistic failure mode (a script in a loop) at a known cost.
"""
import threading
import time
from collections import OrderedDict, deque
from datetime import date, datetime, timezone
from typing import Callable, Deque, Optional


class RateLimiter:
    """Sliding-window request limiter, keyed by caller.

    The key map is bounded and evicted LRU-style: an unbounded dict keyed by
    client IP is itself a memory-exhaustion vector, which rather defeats the
    point of a protective limiter.
    """

    def __init__(
        self,
        max_requests: int,
        window_seconds: float,
        max_keys: int = 4096,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._clock = clock
        self._hits: "OrderedDict[str, Deque[float]]" = OrderedDict()
        self._lock = threading.Lock()

    def check(self, key: str) -> Optional[float]:
        """Register a request. Returns None if allowed, else the number of
        seconds until the caller may retry."""
        if self.max_requests <= 0:
            return None

        now = self._clock()
        cutoff = now - self.window_seconds

        with self._lock:
            hits = self._hits.get(key)
            if hits is None:
                hits = deque()
                self._hits[key] = hits
            self._hits.move_to_end(key)

            while hits and hits[0] <= cutoff:
                hits.popleft()

            if len(hits) >= self.max_requests:
                # Oldest hit leaving the window is when a slot frees up.
                return max(0.0, hits[0] + self.window_seconds - now)

            hits.append(now)

            while len(self._hits) > self.max_keys:
                self._hits.popitem(last=False)

        return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


class DailyBudget:
    """A hard ceiling on billed calls per UTC day.

    UTC rather than local time so the reset point doesn't move with the
    server's timezone configuration.
    """

    def __init__(self, limit: int, today: Callable[[], date] = lambda: datetime.now(timezone.utc).date()):
        self.limit = limit
        self._today = today
        self._day = today()
        self._spent = 0
        self._lock = threading.Lock()

    def _roll(self) -> None:
        current = self._today()
        if current != self._day:
            self._day, self._spent = current, 0

    def try_spend(self, n: int = 1) -> bool:
        """Consume n units of budget. False means the cap is reached and the
        caller must NOT make the billed call."""
        with self._lock:
            self._roll()
            if self.limit >= 0 and self._spent + n > self.limit:
                return False
            self._spent += n
            return True

    @property
    def spent(self) -> int:
        with self._lock:
            self._roll()
            return self._spent

    @property
    def remaining(self) -> int:
        with self._lock:
            self._roll()
            return max(0, self.limit - self._spent)

    def reset(self) -> None:
        with self._lock:
            self._day, self._spent = self._today(), 0
