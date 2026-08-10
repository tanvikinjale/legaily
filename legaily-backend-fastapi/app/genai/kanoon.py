"""Indian Kanoon API client — the live source behind case search.

Replaces (with fallback to) the static local indian_court_cases.json, which
only covers Supreme Court judgments from 2024 onward because that's as far
back as published headnotes go in the free eCourts/AWS Open Data mirror.
Indian Kanoon covers High Courts, tribunals and decades of history.

Facts taken from https://api.indiankanoon.org/documentation/ and /pricing/:
  * Search is POST https://api.indiankanoon.org/search/ with parameters in
    the QUERY STRING, not a body. Sending them as a body returns no results.
  * Auth is a header: `Authorization: Token <token>`.
  * doctypes/fromdate/todate must be folded INTO formInput, not sent as
    separate parameters — as parameters they are silently ignored, whatever
    their docs say. See build_form_input for the measurements.
  * pagenum is 0-based, 10 results a page. There is NO sort parameter —
    relevance order is whatever IK returns.
  * `found` is a human-readable STRING — "1 - 10 of 16430" — not a count,
    whatever the docs say. See _parse_found.
  * /doc/<tid>/ returns the judgment with `doc` as RAW HTML, plus `cites`
    and `citedby` (the docs call these citeList/citedbyList; the live API
    does not) and numcites/numcitedby totals.
  * Calls are billed against a prepaid balance: Rs 0.50 a search, Rs 0.20 a
    document. Hence the LRU caches below — a user paging back and forth, or
    a developer re-running something by hand, shouldn't be billed twice.
  * Their T&Cs make attribution mandatory: anything displaying these results
    must carry a visible "powered by IKanoon" credit. That lives in
    AvailableDocuments.jsx / CaseDetail.jsx, driven by the `source` field.

The mapping below is now confirmed against real responses, not inferred
from their documentation — which was wrong about two field names. Search
hits carry: author, authorid, bench, catids, citation, docsize, docsource,
doctype, fragment, headline, numcitedby, numcites, publishdate, tid, title.
`citation` ("1993 AIR 1960") is unused so far and worth surfacing.
"""
import html
import logging
import re
from collections import OrderedDict
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple

import httpx

from app.core.config import settings
from app.core.guards import kanoon_budget

logger = logging.getLogger(__name__)


class KanoonError(Exception):
    """Any failure talking to Indian Kanoon — network, auth, spent balance,
    or a response we can't parse. Callers treat all of these the same way
    (fall back to local search, or surface an error), so one type is enough."""


class KanoonBudgetError(KanoonError):
    """The local daily cap on billed calls is exhausted — no request was
    made and nothing was spent.

    A subclass so that every existing `except KanoonError` keeps degrading
    gracefully (search falls back to the local dataset), while callers that
    want to say something more useful than "upstream failed" can single it
    out — the judgment reader does, since it has no fallback.
    """


# Same bounded-LRU shape as app/genai/rag.py's document cache. Searches and
# documents are cached separately because they're billed differently and a
# judgment is much larger than a page of snippets.
_CACHE_MAX = 32
_DOC_CACHE_MAX = 16
_cache: "OrderedDict[Tuple, Tuple[List[dict], int]]" = OrderedDict()
_doc_cache: "OrderedDict[str, dict]" = OrderedDict()

_client: Optional[httpx.AsyncClient] = None

# Long enough for a slow legal-search backend, short enough that a hung
# upstream falls back to local search instead of hanging the user's request.
_TIMEOUT = 15.0

# Tags that should become a line break when flattening a judgment's HTML.
_BLOCK_TAGS = {
    "p", "div", "br", "tr", "li", "blockquote", "section", "article",
    "table", "h1", "h2", "h3", "h4", "h5", "h6", "pre",
}


class _TagStripper(HTMLParser):
    """Flattens IK's markup to text.

    Two shapes of markup come back from them: search `headline` snippets
    with <b> around matched terms, and a full judgment's `doc`, which is a
    whole HTML document. Neither is rendered as HTML client-side — piping
    third-party markup through dangerouslySetInnerHTML in a legal-aid app
    isn't a trade worth making for bold highlights and italics.

    With block_breaks on, block-level tags emit newlines so a judgment keeps
    its paragraph structure instead of collapsing into one wall of text.
    """

    def __init__(self, block_breaks: bool = False):
        super().__init__()
        self._parts: List[str] = []
        self._block_breaks = block_breaks
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        # <script>/<style> bodies are text to the parser but noise to a reader.
        if tag in ("script", "style"):
            self._skip_depth += 1
        elif self._block_breaks and tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skip_depth = max(0, self._skip_depth - 1)
        elif self._block_breaks and tag in _BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self._parts.append(data)

    @property
    def text(self) -> str:
        return "".join(self._parts)


# Older judgments come back with one block element per HARD-WRAPPED line of
# the original printed text, not per paragraph — measured on a 1993 Supreme
# Court judgment: 1,385 blocks, 1,245 of them under 60 characters. Joining
# those with blank lines produces an unreadable column one clause wide, so
# they get reflowed. Modern judgments with real paragraphs are left alone.
_WRAP_HINT = 45
_WRAPPED_MEDIAN_MAX = 80


def _looks_hard_wrapped(lines: List[str]) -> bool:
    if len(lines) < 10:
        return False
    lengths = sorted(len(line) for line in lines)
    return lengths[len(lengths) // 2] < _WRAPPED_MEDIAN_MAX


def _reflow(lines: List[str]) -> List[str]:
    """Rejoin hard-wrapped lines into paragraphs.

    A line at or near the wrap width is a continuation; a short one ends the
    paragraph. Standard de-wrapping heuristic, and the reason it's gated on
    _looks_hard_wrapped: applied to genuinely paragraphed text it would
    glue everything together until it happened to hit a short line.
    """
    paragraphs: List[str] = []
    current: List[str] = []
    for line in lines:
        current.append(line)
        if len(line) < _WRAP_HINT:
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    return paragraphs


def strip_html(markup: str, *, preserve_paragraphs: bool = False) -> str:
    parser = _TagStripper(block_breaks=preserve_paragraphs)
    parser.feed(markup or "")
    parser.close()
    text = html.unescape(parser.text)

    if not preserve_paragraphs:
        return " ".join(text.split())

    # Collapse runs of whitespace inside each line and drop blank ones.
    lines = [" ".join(line.split()) for line in text.split("\n")]
    lines = [line for line in lines if line]

    if _looks_hard_wrapped(lines):
        lines = _reflow(lines)

    # Blank lines between paragraphs, for the frontend's whitespace-pre-wrap.
    return "\n\n".join(lines)


def is_configured() -> bool:
    """Whether a token exists. False is a normal state (pre-signup), not an
    error — case_search.py uses the local dataset instead."""
    return bool(settings.indian_kanoon_api_token)


def get_client() -> httpx.AsyncClient:
    """Lazily build the shared async client. Lazy so importing this module
    stays free for the mocked test suite, shared so we aren't paying for a
    TCP+TLS handshake on every search. Closed by app/main.py's lifespan."""
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            base_url=settings.indian_kanoon_base_url,
            timeout=_TIMEOUT,
            headers={
                "Authorization": f"Token {settings.indian_kanoon_api_token}",
                "Accept": "application/json",
            },
        )
    return _client


async def aclose() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


async def _request(path: str, params: Dict[str, str]) -> dict:
    """One billed call to Indian Kanoon. Raises KanoonError on any failure.

    POST with the parameters in the query string — that's what the API
    expects; a JSON body is silently ignored.

    This is the ONLY place an outbound call happens, which is why the daily
    budget is charged here rather than at the routes: callers served from
    the LRU caches never reach this function and so never spend anything.
    """
    # Charged before the call, not after. An attempt that fails may still
    # have been billed upstream, and a guard that only counts successes can
    # be defeated by a stream of failing requests.
    if not kanoon_budget.try_spend():
        logger.error(
            "Indian Kanoon daily call cap (%s) reached — refusing to spend further today",
            kanoon_budget.limit,
        )
        raise KanoonBudgetError(
            f"Daily Indian Kanoon call cap of {kanoon_budget.limit} reached."
        )

    try:
        response = await get_client().post(path, params=params)
    except httpx.HTTPError as exc:
        raise KanoonError(f"Indian Kanoon request failed: {exc}") from exc

    if response.status_code != 200:
        # 401/403 = bad token; 402/403 can also mean a spent prepaid balance.
        raise KanoonError(
            f"Indian Kanoon returned {response.status_code}: {response.text[:200]}"
        )

    try:
        payload = response.json()
    except ValueError as exc:
        raise KanoonError("Indian Kanoon returned a non-JSON response") from exc

    if not isinstance(payload, dict):
        raise KanoonError(f"Unexpected Indian Kanoon payload: {str(payload)[:200]}")

    return payload


def _pick_date(doc: dict) -> str:
    """`publishdate` (ISO, e.g. "1993-03-24") — confirmed against the live
    API for both search hits and documents. The alternatives are kept as a
    cheap hedge; a missing date is a cosmetic gap in the UI, not a reason to
    drop an otherwise good result."""
    for key in ("publishdate", "docdate", "date", "pubdate"):
        value = doc.get(key)
        if value:
            return str(value)
    return ""


def build_form_input(
    query: str,
    doctypes: Optional[str] = None,
    fromdate: Optional[str] = None,
    todate: Optional[str] = None,
) -> str:
    """Fold the filters into the query string itself.

    Indian Kanoon's documentation lists doctypes/fromdate/todate in its
    parameter table. Sending them that way is SILENTLY IGNORED — verified
    against the live API:

        doctypes=supremecourt as a param  -> 1708 hits, 9 of 10 High Courts
        "... doctypes:supremecourt" inline ->   92 hits, 10 of 10 Supreme Court
        fromdate/todate as params          -> 10 of 10 results outside the window
        inline                             ->  0 of 10 outside the window

    No error, no warning — just unfiltered results. Any filter added here
    must be verified the same way rather than trusted to their docs.
    """
    parts = [query.strip()]
    if doctypes:
        parts.append(f"doctypes:{doctypes}")
    if fromdate:
        parts.append(f"fromdate:{fromdate}")
    if todate:
        parts.append(f"todate:{todate}")
    return " ".join(parts)


def _parse_found(raw, fallback: int) -> int:
    """`found` is a human-readable STRING, not a count.

    Observed against the live API: "1 - 10 of 16430". The documentation
    describes it as "the total number of documents matching the query",
    which led to an int() that always raised and silently fell back to the
    page size — making "showing 10 of 10" and killing the Load more button.
    """
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str):
        match = re.search(r"of\s+([\d,]+)", raw)
        if match:
            return int(match.group(1).replace(",", ""))
        digits = raw.replace(",", "").strip()
        if digits.isdigit():
            return int(digits)
    return fallback


def normalize(doc: dict) -> dict:
    """Map an IK `docs[]` element onto the shape /ask already returns, so the
    live and local-fallback paths are indistinguishable to the frontend.

    `url` and `source` are additions — local results carry source="local"
    and no url, which is exactly what the UI branches on.
    """
    tid = doc.get("tid", "")
    return {
        "case_id": str(tid),
        "case_title": strip_html(doc.get("title", "")),
        "description": strip_html(doc.get("headline", "")),
        "court": doc.get("docsource", ""),
        "date": _pick_date(doc),
        "url": f"https://indiankanoon.org/doc/{tid}/" if tid else "",
        "source": "indiankanoon",
    }


def _normalize_citation(entry: dict) -> dict:
    """citeList/citedbyList element shapes aren't documented; they appear to
    mirror search results (tid + title). Read tolerantly."""
    tid = entry.get("tid", "")
    return {
        "case_id": str(tid),
        "case_title": strip_html(entry.get("title", "")),
        "url": f"https://indiankanoon.org/doc/{tid}/" if tid else "",
    }


async def search(
    query: str,
    *,
    doctypes: Optional[str] = None,
    fromdate: Optional[str] = None,
    todate: Optional[str] = None,
    pagenum: int = 0,
) -> Tuple[List[dict], int]:
    """One page of search results, plus IK's total match count (`found`).

    Costs Rs 0.50 per uncached call.
    """
    # Filters go INSIDE formInput, not alongside it — see build_form_input.
    params: Dict[str, str] = {
        "formInput": build_form_input(query, doctypes, fromdate, todate),
        "pagenum": str(pagenum),
    }

    key = (query, doctypes, fromdate, todate, pagenum)
    if key in _cache:
        _cache.move_to_end(key)
        return _cache[key]

    payload = await _request("/search/", params)

    if "docs" not in payload:
        # Their error responses come back as JSON too (e.g. an {"error": ...}
        # for an exhausted balance), so a 200 alone doesn't mean results.
        raise KanoonError(f"Unexpected Indian Kanoon payload: {str(payload)[:200]}")

    cases = [normalize(doc) for doc in payload.get("docs") or []]
    found = _parse_found(payload.get("found"), len(cases))

    _cache[key] = (cases, found)
    while len(_cache) > _CACHE_MAX:
        _cache.popitem(last=False)
    return _cache[key]


async def fetch_doc(tid: str, *, maxcites: int = 5, maxcitedby: int = 5) -> dict:
    """Full judgment text plus its citation lists.

    Costs Rs 0.20 per uncached call. `doc` arrives as raw HTML and is
    flattened to paragraph-separated text here — see _TagStripper.
    """
    key = str(tid)
    if key in _doc_cache:
        _doc_cache.move_to_end(key)
        return _doc_cache[key]

    payload = await _request(
        f"/doc/{tid}/",
        {"maxcites": str(maxcites), "maxcitedby": str(maxcitedby)},
    )

    if "doc" not in payload:
        raise KanoonError(f"Unexpected Indian Kanoon document payload: {str(payload)[:200]}")

    case = {
        "case_id": key,
        "case_title": strip_html(payload.get("title", "")),
        "court": payload.get("docsource", ""),
        "date": _pick_date(payload),
        "text": strip_html(payload.get("doc", ""), preserve_paragraphs=True),
        "url": f"https://indiankanoon.org/doc/{tid}/",
        # The live response uses `cites`/`citedby`. Their documentation calls
        # these citeList/citedbyList, which is simply wrong — reading only
        # those names produced empty citation lists on every real judgment.
        # Both are accepted in case the documented names appear elsewhere.
        "cites": [
            _normalize_citation(c)
            for c in payload.get("cites") or payload.get("citeList") or []
        ],
        "cited_by": [
            _normalize_citation(c)
            for c in payload.get("citedby") or payload.get("citedbyList") or []
        ],
        # Totals, which are much larger than the returned lists (a landmark
        # judgment showed cites=3 returned against numcitedby=690).
        "num_cites": payload.get("numcites") or 0,
        "num_cited_by": payload.get("numcitedby") or 0,
        "source": "indiankanoon",
    }

    _doc_cache[key] = case
    while len(_doc_cache) > _DOC_CACHE_MAX:
        _doc_cache.popitem(last=False)
    return case
