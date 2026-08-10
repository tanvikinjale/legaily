"""Tests for the document sharing endpoints (app/documents/*).

Firebase Storage and email are mocked (app.documents.service.get_bucket,
app.documents.service.send_unique_id_email) — no real network/credentials
needed to run this suite.

These used to assert the judge-upload / lawyer-access behaviour ported from
Node. That behaviour was broken by design: files were stored under
`{email}/{uuid}/` and retrieval listed the prefix for the *caller's own*
email, so nobody but the uploader could ever redeem a code. The tests below
pin the reframed share flow instead — see app/documents/service.py.
"""
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.documents import service
from app.main import app

client = TestClient(app)


# --- POST /api/pdf/upload -----------------------------------------------------

def test_upload_stores_under_a_share_code_not_the_uploader_email():
    """The path must not contain the email — keying on it is exactly what
    made shared files unreachable by the recipient."""
    mock_blob = MagicMock()
    mock_bucket = MagicMock()
    mock_bucket.blob.return_value = mock_blob

    with patch.object(service, "get_bucket", return_value=mock_bucket), patch.object(
        service, "send_unique_id_email"
    ) as mock_email:
        response = client.post(
            "/api/pdf/upload",
            data={"email": "user@example.com"},
            files={"file": ("doc.pdf", b"%PDF-1.4 fake pdf bytes", "application/pdf")},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["code"]  # returned to the caller, not only emailed
    assert body["message"]

    path = mock_bucket.blob.call_args[0][0]
    assert path == f"shares/{body['code']}/doc.pdf"
    assert "user@example.com" not in path
    mock_blob.upload_from_string.assert_called_once()
    # The uploader is still notified so the code isn't only in one browser tab.
    assert mock_email.call_args[0] == ("user@example.com", body["code"])


def test_upload_still_succeeds_when_the_notification_email_fails():
    """The file is already stored by then; losing the upload because SMTP
    hiccuped would be the worse outcome, and the code is in the response."""
    mock_bucket = MagicMock()

    with patch.object(service, "get_bucket", return_value=mock_bucket), patch.object(
        service, "send_unique_id_email", side_effect=Exception("smtp down")
    ):
        response = client.post(
            "/api/pdf/upload",
            data={"email": "user@example.com"},
            files={"file": ("doc.pdf", b"content", "application/pdf")},
        )

    assert response.status_code == 200
    assert response.json()["code"]


def test_upload_codes_are_unique_per_upload():
    mock_bucket = MagicMock()
    codes = set()

    with patch.object(service, "get_bucket", return_value=mock_bucket), patch.object(
        service, "send_unique_id_email"
    ):
        for _ in range(3):
            response = client.post(
                "/api/pdf/upload",
                data={"email": "user@example.com"},
                files={"file": ("doc.pdf", b"content", "application/pdf")},
            )
            codes.add(response.json()["code"])

    assert len(codes) == 3


def test_upload_missing_email_returns_400():
    response = client.post(
        "/api/pdf/upload", files={"file": ("doc.pdf", b"content", "application/pdf")}
    )

    assert response.status_code == 400
    assert response.json() == {"error": "Email is required"}


def test_upload_missing_file_returns_400():
    response = client.post("/api/pdf/upload", data={"email": "user@example.com"})

    assert response.status_code == 400
    assert response.json() == {"error": "No file uploaded"}


# --- POST /api/pdf/access -----------------------------------------------------

def test_access_redeems_a_code_without_any_email():
    """The whole point of the reframe: a recipient who is not the uploader
    can fetch the document with the code alone."""
    mock_blob = MagicMock()
    mock_blob.download_as_bytes.return_value = b"%PDF-1.4 fake pdf bytes"
    mock_blob.name = "shares/uid123/doc.pdf"
    mock_bucket = MagicMock()
    mock_bucket.list_blobs.return_value = [mock_blob]

    with patch.object(service, "get_bucket", return_value=mock_bucket):
        response = client.post("/api/pdf/access", json={"uniqueID": "uid123"})

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert 'filename="doc.pdf"' in response.headers["content-disposition"]
    assert response.content == b"%PDF-1.4 fake pdf bytes"
    # Looked up by code alone.
    assert mock_bucket.list_blobs.call_args.kwargs["prefix"] == "shares/uid123/"


def test_access_ignores_a_stray_email_field():
    """An older caller may still post `email`; it must not change the lookup
    rather than quietly scoping it to the wrong prefix."""
    mock_blob = MagicMock()
    mock_blob.download_as_bytes.return_value = b"pdf"
    mock_blob.name = "shares/uid123/doc.pdf"
    mock_bucket = MagicMock()
    mock_bucket.list_blobs.return_value = [mock_blob]

    with patch.object(service, "get_bucket", return_value=mock_bucket):
        response = client.post(
            "/api/pdf/access",
            json={"uniqueID": "uid123", "email": "someone@example.com"},
        )

    assert response.status_code == 200
    assert mock_bucket.list_blobs.call_args.kwargs["prefix"] == "shares/uid123/"


def test_access_missing_code_returns_400():
    response = client.post("/api/pdf/access", json={})

    assert response.status_code == 400
    assert response.json() == {"error": "Missing share code"}


def test_access_unknown_code_returns_404():
    mock_bucket = MagicMock()
    mock_bucket.list_blobs.return_value = []

    with patch.object(service, "get_bucket", return_value=mock_bucket):
        response = client.post("/api/pdf/access", json={"uniqueID": "missing"})

    assert response.status_code == 404
    assert response.json() == {"error": "No document found for that share code"}
