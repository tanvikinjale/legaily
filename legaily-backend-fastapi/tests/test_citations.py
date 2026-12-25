"""Quote checking (app/genai/citations.py), against real generated PDFs."""
import io

import pytest
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

from app.genai.citations import check_quotes
from app.genai.schemas import QuotedPassage


def _pdf(*pages):
    buffer, style, story = io.BytesIO(), getSampleStyleSheet()["Normal"], []
    for text in pages:
        story += [Paragraph(text, style), PageBreak()]
    SimpleDocTemplate(buffer).build(story)
    return buffer.getvalue()


AGREEMENT = _pdf(
    "1. The Licensor grants the Licensee use of Flat 12, Test Towers, Pune.",
    "2. The Licensee shall indemnify the Licensor against all losses arising from any breach "
    "of this agreement, including legal costs reasonably incurred in recovering possession of "
    "the premises. A penalty of Rs. 11,250 per day is payable.",
)


def _check(quote, page=2, pdf=AGREEMENT):
    return check_quotes(pdf, [QuotedPassage(page=page, quote=quote)])[0]


def test_a_real_quote_is_verified_across_line_breaks_case_and_punctuation():
    source = _check("the licensee shall indemnify the Licensor against all losses arising from any breach of this agreement including legal costs")
    assert (source.status, source.page) == ("verified", 2)


def test_a_page_number_off_by_one_is_corrected():
    source = _check("A penalty of Rs. 11,250 per day", page=1)
    assert (source.status, source.page) == ("verified", 2)


@pytest.mark.parametrize(
    "quote",
    [
        "The Licensee may keep pets on the premises.",
        "A penalty of Rs. 12,250 per day",
        "1,250 per day",  # inside 11,250
        "Rs. 11.250 per day",
        "Rs. 11",  # cut out of 11,250
        "The Licensee shall not indemnify the Licensor",
    ],
)
def test_invented_or_altered_wording_is_not_found(quote):
    assert _check(quote).status == "not_found"


def test_a_page_that_does_not_exist_is_not_found():
    assert _check("Flat 12, Test Towers", page=40).status == "not_found"


def test_a_scan_is_unchecked_not_accused():
    assert _check("anything at all", page=1, pdf=_pdf("&nbsp;")).status == "unchecked"


def test_an_unmatched_hindi_quote_is_unchecked():
    # Indian-language PDFs often extract as garbage, so no match proves nothing.
    assert _check("लाइसेंस शुल्क देय है").status == "unchecked"


def test_an_unreadable_pdf_keeps_the_quotes():
    assert _check("Flat 12", pdf=b"%PDF-1.4 broken").status == "unchecked"


def test_blank_quotes_are_dropped():
    assert check_quotes(AGREEMENT, [QuotedPassage(page=1, quote="  ")]) == []
