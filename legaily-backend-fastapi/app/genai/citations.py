"""Checks that the passages Doc.AI quotes really are in the uploaded PDF.

A model can produce a quote that reads perfectly and isn't in the document,
which in a legal tool is worse than no quote. So each one is looked up in the
PDF's own text layer. This is the ONLY use of extracted text: Gemini still
reads the PDF itself (see app/genai/rag.py for why).

Three outcomes, because "we couldn't look" is not "it isn't there":

  * verified:  the exact wording is on the page (corrected by one if the
               model miscounted)
  * not_found: the page has readable text and the wording isn't in it
  * unchecked: no usable text. Scans have none, and Indian-language PDFs
               often extract as garbled characters, so a failed match there
               proves nothing
"""
import io
import logging
import unicodedata
from itertools import groupby
from typing import List, Optional

from pypdf import PdfReader

from app.genai.schemas import DocumentSource, QuotedPassage

logger = logging.getLogger(__name__)

# Below this a page is treated as a scan (perhaps with a stamped page number).
_MIN_PAGE_TEXT = 20


def _is_text(char: str) -> bool:
    # Marks (M) matter: Indic vowel signs are marks, not letters.
    return unicodedata.category(char)[0] in "LNM"


def _normalize(text: str) -> str:
    """Ignore case, spacing, line breaks and punctuation, which extraction
    mangles, but keep what separates digits: 1,250 and 12.50 must differ."""
    runs = [
        (is_text, "".join(chars))
        for is_text, chars in groupby(unicodedata.normalize("NFKC", text).casefold(), _is_text)
    ]
    out = []
    for i, (is_text, run) in enumerate(runs):
        if is_text:
            out.append(run)
        elif 0 < i < len(runs) - 1 and runs[i - 1][1][-1].isdigit() and runs[i + 1][1][0].isdigit():
            out.append(run if run in {".", ",", "/", ":", "-"} else " ")
    return "".join(out)


def _contains(page: str, quote: str) -> bool:
    start = page.find(quote)
    while start != -1:
        before, after = page[:start], page[start + len(quote):]
        # "1,250 per day" must not match inside "11,250 per day".
        cut_before = quote[0].isdigit() and before[-1:].isdigit() or (
            quote[0].isdigit() and before[-1:] in {".", ","} and before[-2:-1].isdigit()
        )
        cut_after = quote[-1].isdigit() and (
            after[:1].isdigit() or (after[:1] in {".", ","} and after[1:2].isdigit())
        )
        if not cut_before and not cut_after:
            return True
        start = page.find(quote, start + 1)
    return False


def _mostly_non_latin(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return sum(not c.isascii() for c in letters) > len(letters) / 2


def find_quotes(text: str, quotes: List[str]) -> List[Optional[int]]:
    """For text we already hold (a judgment): the index of the "\\n\\n"
    separated paragraph each quote is in, or None if its wording isn't there.
    A quote running over a paragraph break gets the paragraph it starts in."""
    paragraphs = [_normalize(p) for p in text.split("\n\n")]

    def find(quote: str) -> Optional[int]:
        wanted = _normalize(quote)
        if not wanted:
            return None
        for i, paragraph in enumerate(paragraphs):
            if _contains(paragraph, wanted):
                return i
        for i in range(len(paragraphs) - 1):
            if _contains(paragraphs[i] + paragraphs[i + 1], wanted):
                return i
        return None

    return [find(q) for q in quotes]


def check_quotes(pdf_bytes: bytes, passages: List[QuotedPassage]) -> List[DocumentSource]:
    """Blocking (CPU-bound): call through a threadpool. Never raises, since a
    PDF we can't parse must not cost the user an answer they already have."""
    passages = [p for p in passages if p.quote.strip()]
    if not passages:
        return []

    pages: dict[int, str] = {}
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        total = len(reader.pages)
    except Exception as exc:  # noqa: BLE001 - encrypted, damaged, ...
        logger.warning("Could not open PDF to check quotes: %s", type(exc).__name__)
        reader, total = None, 0

    def page_text(number: int) -> str:
        if number not in pages:
            try:
                pages[number] = _normalize(reader.pages[number - 1].extract_text() or "")
            except Exception as exc:  # noqa: BLE001
                logger.warning("Could not extract page text: %s", type(exc).__name__)
                pages[number] = ""
        return pages[number]

    def check(passage: QuotedPassage) -> DocumentSource:
        quote, page = _normalize(passage.quote), passage.page
        nearby = [n for n in (page, page - 1, page + 1) if 1 <= n <= total]
        for number in nearby:
            if quote and _contains(page_text(number), quote):
                return DocumentSource(page=number, quote=passage.quote.strip(), status="verified")
        readable = not nearby or len(page_text(nearby[0])) >= _MIN_PAGE_TEXT
        unsure = reader is None or not quote or not readable or _mostly_non_latin(passage.quote)
        return DocumentSource(
            page=page, quote=passage.quote.strip(), status="unchecked" if unsure else "not_found"
        )

    return [check(p) for p in passages]
