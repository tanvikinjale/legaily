"""Tests for the migrated draft endpoints (app/drafts/*).

Firebase Storage/Firestore and outbound HTTP fetches are mocked — no real
network/credentials needed. convertFile's PDF/DOCX generation runs for
real (it involves no external services), so these tests also catch
generation crashes, not just HTTP-shape mismatches.
"""
import io
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.drafts import service
from app.main import app

client = TestClient(app)
pytestmark = pytest.mark.usefixtures("signed_in")


# --- GET /api/drafts/getAllTemplateNames --------------------------------------

def test_get_all_template_names_matches_node_shape():
    mock_blob = MagicMock()
    mock_blob.name = "templates/nda.txt"
    mock_bucket = MagicMock()
    mock_bucket.list_blobs.return_value = [mock_blob]

    with patch.object(service, "get_bucket", return_value=mock_bucket):
        response = client.get("/api/drafts/getAllTemplateNames")

    assert response.status_code == 200
    assert response.json() == [{"name": "nda", "file": "nda.txt"}]


# --- GET /api/drafts/getTemplate ------------------------------------------------

def test_get_template_reads_from_the_templates_folder():
    bucket = MagicMock()
    bucket.get_blob.return_value.download_as_bytes.return_value = "Dear ₹ {{party}}".encode()

    with patch.object(service, "get_bucket", return_value=bucket):
        response = client.get("/api/drafts/getTemplate", params={"file": "nda.txt"})

    assert response.status_code == 200
    assert response.text == "Dear ₹ {{party}}"
    bucket.get_blob.assert_called_once_with("templates/nda.txt")


def test_get_template_never_fetches_a_url():
    """It used to GET any URL supplied, including internal addresses."""
    bucket = MagicMock()
    bucket.get_blob.return_value = None
    url = "http://169.254.169.254/latest/meta-data"

    with patch.object(service, "get_bucket", return_value=bucket):
        assert client.get("/api/drafts/getTemplate", params={"url": url}).status_code == 400
        assert client.get("/api/drafts/getTemplate", params={"file": url}).status_code == 404

    bucket.get_blob.assert_called_once_with(f"templates/{url}")


# --- POST /api/drafts/convertFile — errors are plain text in Node, not JSON --

def test_convert_file_missing_fields_returns_plain_text_400_like_node():
    response = client.post("/api/drafts/convertFile", json={})

    assert response.status_code == 400
    assert response.text == "Missing content, fileType, or fileName."
    assert response.headers["content-type"].startswith("text/plain")


def test_convert_file_unsupported_type_returns_plain_text_400_like_node():
    response = client.post(
        "/api/drafts/convertFile",
        json={"content": "hello", "fileType": "txt", "fileName": "doc"},
    )

    assert response.status_code == 400
    assert response.text == "Unsupported file type."


def test_convert_file_pdf_returns_downloadable_pdf():
    response = client.post(
        "/api/drafts/convertFile",
        json={"content": "Hello **world**\nSecond line", "fileType": "pdf", "fileName": "letter"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert 'filename="letter.pdf"' in response.headers["content-disposition"]
    assert response.content.startswith(b"%PDF")


def test_convert_file_docx_returns_downloadable_docx():
    response = client.post(
        "/api/drafts/convertFile",
        json={
            "content": "**Bold** and __underlined__ text",
            "fileType": "docx",
            "fileName": "letter",
        },
    )

    assert response.status_code == 200
    assert (
        response.headers["content-type"]
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert 'filename="letter.docx"' in response.headers["content-disposition"]
    # DOCX files are zip archives — "PK" is the zip local-file-header magic.
    assert response.content.startswith(b"PK")


# --- parseFormattedContent port — same character-scan as draftController.js ---

def test_parse_formatted_content_handles_all_three_markers():
    paragraphs = service._parse_formatted_content("Hello **bold** and __under__ and ==center==")

    assert paragraphs == [
        {
            "runs": [
                {"text": "Hello "},
                {"text": "bold", "bold": True},
                {"text": " and "},
                {"text": "under", "underline": True},
                {"text": " and "},
                {"text": "center"},
            ],
            # A centre marker anywhere on the line centres the paragraph;
            # alignment is a paragraph property, not a run one.
            "alignment": "center",
        }
    ]


def test_parse_formatted_content_closed_center_markers_keep_their_text():
    """Regression test for the fixed bug: `==...==` used to produce a
    centred EMPTY paragraph — the enclosed text was silently deleted and
    the toggle flipped back so it wasn't even centred. See the divergence
    note in _parse_formatted_content."""
    paragraphs = service._parse_formatted_content("==Centered text==")

    assert paragraphs == [{"runs": [{"text": "Centered text"}], "alignment": "center"}]


def test_parse_formatted_content_unclosed_center_marker_works():
    """The open-only form the bundled templates use — unchanged by the fix,
    which is the point: those templates render identically either way."""
    paragraphs = service._parse_formatted_content("==Centered text")

    assert paragraphs == [{"runs": [{"text": "Centered text"}], "alignment": "center"}]


def test_parse_formatted_content_keeps_emphasis_inside_a_centred_line():
    paragraphs = service._parse_formatted_content("==**IN THE HIGH COURT**==")

    assert paragraphs == [
        {"runs": [{"text": "IN THE HIGH COURT", "bold": True}], "alignment": "center"}
    ]


def test_parse_formatted_content_leaves_unmarked_lines_alone():
    paragraphs = service._parse_formatted_content("Plain line\nSecond line")

    assert paragraphs == [
        {"runs": [{"text": "Plain line"}], "alignment": "left"},
        {"runs": [{"text": "Second line"}], "alignment": "left"},
    ]


# --- POST /api/drafts/saveDraft ------------------------------------------------
# Node's live saveDraft is a no-op stub that always returns success; this
# activates the validation + Firestore write its controller had written but
# commented out — see app/drafts/service.save_draft and app/drafts/router.py.

def test_save_draft_success_matches_node_shape():
    mock_doc_ref = MagicMock()
    mock_firestore = MagicMock()
    mock_firestore.collection.return_value.document.return_value = mock_doc_ref

    with patch.object(service, "get_firestore_client", return_value=mock_firestore):
        response = client.post(
            "/api/drafts/saveDraft", json={"documentContent": "draft text"}
        )

    assert response.status_code == 200
    assert response.json() == {"message": "Draft saved successfully"}
    mock_firestore.collection.assert_called_once_with("drafts")
    mock_firestore.collection.return_value.document.assert_called_once_with("user123")
    mock_doc_ref.set.assert_called_once_with({"content": "draft text"})


# --- templates: common + per-user -----------------------------------------

def test_common_templates_come_from_firestore_when_present():
    firestore = MagicMock()
    doc = MagicMock()
    doc.to_dict.return_value = {
        "id": "edited-notice",
        "name": "Edited In Console",
        "category": "Notices",
        "description": "",
        "content": "==EDITED",
    }
    firestore.collection.return_value.stream.return_value = [doc]

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.get("/api/drafts/commonTemplates")

    assert response.status_code == 200
    assert response.json()[0]["name"] == "Edited In Console"
    firestore.collection.assert_called_with("common_templates")


def test_common_templates_seed_firestore_when_it_is_empty():
    firestore = MagicMock()
    firestore.collection.return_value.stream.return_value = []

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.get("/api/drafts/commonTemplates")

    assert response.status_code == 200
    assert len(response.json()) == len(service.COMMON_TEMPLATES)
    firestore.batch.return_value.commit.assert_called_once()


def test_common_templates_fall_back_to_the_bundle_without_credentials():
    """A drafting tool showing an empty template list because a service
    account is missing is worse than one serving the bundled copies."""
    with patch.object(service, "get_firestore_client", side_effect=Exception("no creds")):
        response = client.get("/api/drafts/commonTemplates")

    assert response.status_code == 200
    body = response.json()
    assert len(body) == len(service.COMMON_TEMPLATES)
    assert all(t["content"].strip() for t in body)
    assert {"id", "name", "category", "content"} <= set(body[0])


def test_common_templates_seeding_failure_still_serves_the_bundle():
    firestore = MagicMock()
    firestore.collection.return_value.stream.return_value = []
    firestore.batch.return_value.commit.side_effect = Exception("permission denied")

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.get("/api/drafts/commonTemplates")

    assert response.status_code == 200
    assert len(response.json()) == len(service.COMMON_TEMPLATES)


def test_common_template_ids_are_unique():
    ids = [t["id"] for t in client.get("/api/drafts/commonTemplates").json()]

    assert len(ids) == len(set(ids))


# --- PDF export now honours the markup ------------------------------------

def test_pdf_export_applies_formatting_instead_of_printing_the_markers():
    """The Node PDF branch ignored markup and printed literal ** and == into
    the document. Both export buttons should produce the same-looking file."""
    pdf = service._build_pdf("==**IN THE HIGH COURT**==\n\nPlain body text.")

    assert pdf.startswith(b"%PDF")
    # The markers must not survive into the rendered text.
    assert b"**" not in pdf
    assert b"==" not in pdf


def test_runs_to_pdf_markup_escapes_before_adding_tags():
    """A draft containing < or & must not be able to inject ReportLab
    markup into the PDF."""
    markup = service._runs_to_pdf_markup(
        [{"text": "a < b & c", "bold": True}, {"text": "<u>raw</u>"}]
    )

    assert markup == "<b>a &lt; b &amp; c</b>&lt;u&gt;raw&lt;/u&gt;"


def test_pdf_centres_the_same_paragraphs_docx_does():
    paragraphs = service._parse_formatted_content("==Heading==\nBody")

    assert [p["alignment"] for p in paragraphs] == ["center", "left"]
    # And the PDF builder consumes exactly that, so the two stay in step.
    assert service._build_pdf("==Heading==\nBody").startswith(b"%PDF")


# --- uploading a Word file as a user template ------------------------------

def _docx_bytes(paragraphs):
    """Build a real .docx in memory: (text, bold, underline, centre)."""
    from docx import Document as NewDocument
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    document = NewDocument()
    for text, bold, underline, centre in paragraphs:
        para = document.add_paragraph()
        run = para.add_run(text)
        run.bold = bold
        run.underline = underline
        if centre:
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def test_docx_to_markup_round_trips_formatting():
    data = _docx_bytes(
        [
            ("IN THE HIGH COURT", True, False, True),
            ("Plain paragraph.", False, False, False),
            ("Underlined bit", False, True, False),
        ]
    )

    markup = service.docx_to_markup(data)

    assert markup == (
        "==**IN THE HIGH COURT**==\n"
        "Plain paragraph.\n"
        "__Underlined bit__"
    )


def test_docx_markup_survives_a_round_trip_through_the_parser():
    """Import then re-parse: what the user uploaded is what the editor and
    the exporters see. Only safe to emit the closed `==` form because that
    parser bug is fixed."""
    data = _docx_bytes([("CENTRED TITLE", True, False, True)])

    parsed = service._parse_formatted_content(service.docx_to_markup(data))

    assert parsed == [
        {"runs": [{"text": "CENTRED TITLE", "bold": True}], "alignment": "center"}
    ]


def test_upload_word_template_saves_it_for_the_user():
    firestore, templates = _mock_firestore()
    data = _docx_bytes([("My standard notice", False, False, False)])

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.post(
            "/api/drafts/userTemplates/upload",
            files={
                "file": (
                    "notice.docx",
                    data,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "notice"  # falls back to the filename stem
    assert "My standard notice" in body["content"]
    templates.document.return_value.set.assert_called_once()


def test_upload_rejects_legacy_doc_with_a_useful_message():
    response = client.post(
        "/api/drafts/userTemplates/upload",
        files={"file": ("old.doc", b"\xd0\xcf\x11\xe0", "application/msword")},
    )

    assert response.status_code == 400
    assert "save as .docx" in response.json()["error"]


def test_upload_rejects_a_file_that_is_not_a_word_document():
    response = client.post(
        "/api/drafts/userTemplates/upload",
        files={"file": ("broken.docx", b"not a zip at all", "application/octet-stream")},
    )

    assert response.status_code == 400
    assert "could not be read" in response.json()["error"]


def test_upload_rejects_an_empty_document():
    firestore, _ = _mock_firestore()

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.post(
            "/api/drafts/userTemplates/upload",
            files={"file": ("empty.docx", _docx_bytes([]), "application/octet-stream")},
        )

    assert response.status_code == 422


def test_upload_accepts_plain_text_too():
    firestore, _ = _mock_firestore()

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.post(
            "/api/drafts/userTemplates/upload",
            data={"name": "From text"},
            files={"file": ("notes.txt", "Hello **world**".encode(), "text/plain")},
        )

    assert response.status_code == 200
    assert response.json()["name"] == "From text"


def test_common_templates_centre_their_headings():
    """Every bundled template should have at least one centred line — a
    title, court name or heading. Guards against a template being written
    as an undifferentiated wall of text."""
    for template in client.get("/api/drafts/commonTemplates").json():
        paragraphs = service._parse_formatted_content(template["content"])
        centred = [p for p in paragraphs if p["alignment"] == "center"]
        assert centred, f"{template['id']} has no centred heading"
        # And the centred lines must actually carry text — the failure mode
        # of the old parser was a centred blank line.
        assert all(p["runs"] for p in centred), f"{template['id']} has an empty centred line"


def _mock_firestore():
    templates = MagicMock()
    firestore = MagicMock()
    firestore.collection.return_value.document.return_value.collection.return_value = templates
    return firestore, templates


def test_save_user_template_writes_to_a_per_user_subcollection():
    firestore, templates = _mock_firestore()

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.post(
            "/api/drafts/userTemplates",
            json={"name": "My Notice", "content": "Body"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "My Notice"
    assert body["id"].startswith("my-notice-")
    firestore.collection.assert_called_once_with("draft_templates")
    firestore.collection.return_value.document.assert_called_once_with("user123")
    templates.document.return_value.set.assert_called_once()


def test_save_user_template_rejects_empty_name_or_content():
    for payload in (
        {"name": "   ", "content": "Body"},
        {"name": "Name", "content": "  "},
    ):
        response = client.post("/api/drafts/userTemplates", json=payload)
        assert response.status_code == 400
        assert "required" in response.json()["error"]


def test_list_user_templates_returns_the_users_saved_templates():
    firestore, templates = _mock_firestore()
    doc = MagicMock()
    doc.to_dict.return_value = {
        "id": "my-notice-1",
        "name": "My Notice",
        "category": "My templates",
        "description": "",
        "content": "Body",
    }
    templates.stream.return_value = [doc]

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.get("/api/drafts/userTemplates")

    assert response.status_code == 200
    assert response.json()[0]["name"] == "My Notice"


def test_delete_user_template():
    firestore, templates = _mock_firestore()

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.delete(
            "/api/drafts/userTemplates/my-notice-1"
        )

    assert response.status_code == 200
    templates.document.assert_called_once_with("my-notice-1")
    templates.document.return_value.delete.assert_called_once()


def test_user_templates_route_is_not_shadowed_by_get_template():
    """Both live under /api/drafts; a regression in route order would send
    this to the open-URL fetcher instead."""
    firestore, templates = _mock_firestore()
    templates.stream.return_value = []

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.get("/api/drafts/userTemplates")

    assert response.json() == []


def test_save_draft_missing_fields_returns_400():
    response = client.post("/api/drafts/saveDraft", json={})

    assert response.status_code == 400
    assert response.json() == {"error": "User ID and document content are required."}
