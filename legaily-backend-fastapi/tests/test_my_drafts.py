"""The user's own drafts (/api/drafts/mine) and what the exports do with them."""
import io
from unittest.mock import MagicMock, patch

import pytest
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.drafts import pdf_fonts, service
from app.drafts.templates import COMMON_TEMPLATES
from app.main import app

pytestmark = pytest.mark.usefixtures("signed_in")
client = TestClient(app)


class FakeDocument:
    def __init__(self, data=None):
        self.data = data

    def get(self, transaction=None):
        snapshot = MagicMock(exists=self.data is not None)
        snapshot.to_dict.return_value = self.data
        return snapshot


class FakeTransaction:
    def set(self, document, data):
        document.data = data


def write(document, revision, editor="tab-1", content="text"):
    draft = {"id": "d1", "name": "N", "content": content, "editor": editor}
    return service._write_draft(FakeTransaction(), document, draft, revision)


# --- saving ---------------------------------------------------------------


def test_each_save_raises_the_revision():
    document = FakeDocument()

    assert write(document, 0)["revision"] == 1
    assert write(document, 1, content="more")["revision"] == 2
    assert document.data["content"] == "more"


def test_an_old_tab_cannot_overwrite_newer_text():
    document = FakeDocument()
    write(document, 0)
    write(document, 1, editor="tab-2", content="newer")

    assert write(document, 1, editor="tab-1", content="old") is None
    assert document.data["content"] == "newer"


def test_the_same_editor_can_resend_a_save_whose_answer_was_lost():
    document = FakeDocument()
    write(document, 0)

    assert write(document, 0, content="typed since")["content"] == "typed since"


def test_saving_does_not_bring_back_a_draft_deleted_elsewhere():
    document = FakeDocument()

    assert write(document, 3) is None
    assert document.data is None


def test_save_route_returns_the_revision_and_not_the_text():
    saved = {"id": "d1", "name": "N", "content": "C", "revision": 1, "updated_at": "t", "editor": "e"}
    with patch.object(service, "get_firestore_client"), patch.object(
        service, "_write_draft", return_value=saved
    ):
        response = client.put("/api/drafts/mine/d1", json={"name": "N", "content": "C"})

    assert response.status_code == 200
    assert response.json() == {"id": "d1", "name": "N", "revision": 1, "updated_at": "t"}


def test_save_route_reports_a_conflict():
    with patch.object(service, "get_firestore_client"), patch.object(
        service, "_write_draft", return_value=None
    ):
        response = client.put("/api/drafts/mine/d1", json={"content": "C", "revision": 1})

    assert response.status_code == 409
    assert "somewhere else" in response.json()["error"]


def test_a_draft_too_big_for_firestore_is_refused_with_a_reason():
    response = client.put("/api/drafts/mine/d1", json={"content": "धा" * 200_000})

    assert response.status_code == 413
    assert "too long" in response.json()["error"]


def test_draft_ids_are_checked():
    assert client.put("/api/drafts/mine/a.b", json={"content": "C"}).status_code == 422


# --- listing and opening ----------------------------------------------------


def _firestore(old=None, items=()):
    firestore = MagicMock()
    parent = firestore.collection.return_value.document.return_value
    parent.get.return_value = FakeDocument(old).get()
    parent.collection.return_value.select.return_value.stream.return_value = [
        FakeDocument(item).get() for item in items
    ]
    return firestore, parent


def test_drafts_are_listed_newest_first():
    items = [{"id": i, "name": i, "updated_at": at} for i, at in (("a", "2026-01"), ("b", "2026-02"))]
    firestore, _ = _firestore(items=items)
    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.get("/api/drafts/mine")

    assert [d["id"] for d in response.json()] == ["b", "a"]


def test_the_old_single_draft_is_moved_into_the_list():
    firestore, parent = _firestore(old={"content": "kept"})
    with patch.object(service, "get_firestore_client", return_value=firestore):
        service.list_drafts("user123")

    batch = firestore.batch.return_value
    assert batch.set.call_args[0][1]["content"] == "kept"
    batch.delete.assert_called_once_with(parent)
    batch.commit.assert_called_once()


def test_opening_a_missing_draft_is_a_404():
    firestore = MagicMock()
    items = firestore.collection.return_value.document.return_value.collection.return_value
    items.document.return_value.get.return_value.exists = False
    with patch.object(service, "get_firestore_client", return_value=firestore):
        assert client.get("/api/drafts/mine/d1").status_code == 404


# --- exports ----------------------------------------------------------------


def _pdf_text(content):
    return PdfReader(io.BytesIO(service._build_pdf(content))).pages[0].extract_text()


def test_bold_and_underline_can_be_combined():
    both = {"text": "both", "bold": True, "underline": True}

    assert service._parse_formatted_content("__**both**__")[0]["runs"] == [both]
    assert service._parse_formatted_content("**__both__**")[0]["runs"] == [both]


def test_a_blank_to_fill_in_is_not_an_underline_marker():
    parsed = service._parse_formatted_content("==BAIL APPLICATION No. ______ of [YEAR]")

    assert parsed == [
        {"runs": [{"text": "BAIL APPLICATION No. ______ of [YEAR]"}], "alignment": "center"}
    ]


def test_pdf_has_the_rupee_sign_and_no_boxes():
    text = _pdf_text("Pay ₹500")

    assert "₹500" in text
    assert "\u25a0" not in text


def test_hindi_is_shaped():
    """The vowel sign is typed after its letter but drawn before it."""
    pdf_fonts.coverage()
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph

    style = ParagraphStyle(name="x", fontName="Times-Roman", fontSize=12, shaping=1)
    markup = service._runs_to_pdf_markup([{"text": "(कि", "bold": True}, {"text": ") x"}])
    with patch.object(
        pdf_fonts, "shapeFragWord", side_effect=pdf_fonts.shapeFragWord
    ) as shape:
        Paragraph(markup, style).wrap(400, 400)

    # Shaped apart from the bracket, which is in another font.
    pieces = [call.args[0][1:] for call in shape.call_args_list]
    assert ["कि"] in [[text for _, text in piece] for piece in pieces]
    word = next(call.args[0] for call in shape.call_args_list if call.args[0][1][1] == "कि")
    assert type(pdf_fonts.shapeFragWord(word)).__name__ == "ShapedFragWord"


def test_every_bundled_font_has_a_bold():
    for name in pdf_fonts.FONT_NAMES:
        for weight in ("Regular", "Bold"):
            assert (pdf_fonts.FONT_DIR / f"{name}-{weight}.ttf").exists()


def test_pdf_refuses_what_it_cannot_draw_and_word_accepts_it():
    body = {"content": "اردو", "fileName": "draft"}
    refused = client.post("/api/drafts/convertFile", json={**body, "fileType": "pdf"})

    assert refused.status_code == 422
    assert "Word" in refused.text
    assert client.post("/api/drafts/convertFile", json={**body, "fileType": "docx"}).status_code == 200


def test_a_long_gap_goes_to_the_right_margin():
    split = lambda line: service._split_at_gap(service._parse_formatted_content(line)[0])  # noqa: E731

    assert split("[NAME]" + " " * 44 + "... Petitioner") == (
        [{"text": "[NAME]"}],
        [{"text": "... Petitioner"}],
    )
    assert split(" " * 60 + "**DEPONENT**") == ([], [{"text": "DEPONENT", "bold": True}])
    assert split(" " * 40 + "x" * 80) == ([], [{"text": "x" * 80}])
    # An ordinary indent, and long text after a gap, stay where they are.
    assert split(" " * 8 + "Flat 3")[1] is None
    assert split("1." + " " * 10 + "x" * 80)[1] is None


def test_right_aligned_text_survives_word_and_back():
    content = "[NAME]" + " " * 40 + "**TENANT**\n" + " " * 40 + "**DEPONENT**"
    data = service._build_docx(content)

    assert Document(io.BytesIO(data)).paragraphs[1].alignment == WD_ALIGN_PARAGRAPH.RIGHT
    assert service.docx_to_markup(data) == content


def test_neighbouring_word_runs_do_not_turn_into_a_blank():
    document = Document()
    paragraph = document.add_paragraph()
    for text, bold in (("one ", False), ("two", True)):
        run = paragraph.add_run(text)
        run.underline = True
        run.bold = bold
    buffer = io.BytesIO()
    document.save(buffer)

    runs = service._parse_formatted_content(service.docx_to_markup(buffer.getvalue()))[0]["runs"]
    assert runs == [
        {"text": "one ", "underline": True},
        {"text": "two", "bold": True, "underline": True},
    ]


@pytest.mark.parametrize("template", COMMON_TEMPLATES, ids=lambda t: t["id"])
def test_every_common_template_exports(template):
    assert service._build_pdf(template["content"]).startswith(b"%PDF")
    assert service._build_docx(template["content"]).startswith(b"PK")
