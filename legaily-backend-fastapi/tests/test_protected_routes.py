"""User-owned data is only reachable with a verified Firebase ID token.

These go through the real get_current_user dependency; only the
cryptographic check itself (verify_firebase_token) is mocked.
"""
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.auth import service as auth_service
from app.cases import service as cases_service
from app.chats import service as chats_service
from app.documents import service as documents_service
from app.diary import service as diary_service
from app.drafts import service as drafts_service
from app.main import app
from app.profile import service as profile_service

client = TestClient(app)

FILE = {"file": ("a.txt", b"Body", "text/plain")}

# Each names a victim's id the way the old API accepted it.
PROTECTED = [
    ("GET", "/api/cases/saved", {"params": {"userId": "victim"}}),
    ("POST", "/api/cases/saved", {"json": {"userId": "victim", "case_id": "1"}}),
    ("PATCH", "/api/cases/saved/1", {"json": {"userId": "victim", "note": "n"}}),
    ("DELETE", "/api/cases/saved/1", {"params": {"userId": "victim"}}),
    ("GET", "/api/drafts/userTemplates", {"params": {"userId": "victim"}}),
    ("POST", "/api/drafts/userTemplates", {"json": {"userId": "victim", "name": "N", "content": "C"}}),
    ("POST", "/api/drafts/userTemplates/upload", {"data": {"userId": "victim"}, "files": FILE}),
    ("DELETE", "/api/drafts/userTemplates/t1", {"params": {"userId": "victim"}}),
    ("GET", "/api/drafts/mine", {"params": {"userId": "victim"}}),
    ("PUT", "/api/drafts/mine/d1", {"json": {"userId": "victim", "name": "N", "content": "C"}}),
    ("DELETE", "/api/drafts/mine/d1", {"params": {"userId": "victim"}}),
    ("GET", "/api/chats", {"params": {"userId": "victim"}}),
    ("DELETE", "/api/chats", {"params": {"userId": "victim"}}),
    ("DELETE", "/api/chats/c1", {"params": {"userId": "victim"}}),
    ("GET", "/api/diary", {"params": {"userId": "victim"}}),
    (
        "PUT",
        "/api/diary/m1",
        {"json": {"userId": "victim", "matter_no": "N", "hearings": [{"id": "aaaaa", "date": "2026-01-01"}]}},
    ),
    ("DELETE", "/api/diary/m1", {"params": {"userId": "victim"}}),
    ("GET", "/api/profile", {"params": {"userId": "victim"}}),
    ("PUT", "/api/profile", {"json": {"userId": "victim", "displayName": "X"}}),
]
UPLOAD = ("POST", "/api/pdf/upload", {"data": {"email": "victim@example.com"}, "files": FILE})


@pytest.mark.parametrize("method,url,kwargs", PROTECTED + [UPLOAD])
def test_rejects_a_request_without_a_token(method, url, kwargs):
    response = client.request(method, url, **kwargs)

    assert response.status_code == 401
    assert response.json() == {"error": "User not authenticated"}


@pytest.mark.parametrize("method,url,kwargs", PROTECTED + [UPLOAD])
def test_rejects_an_invalid_token(method, url, kwargs):
    with patch.object(auth_service, "verify_firebase_token", return_value=None):
        response = client.request(method, url, headers={"Authorization": "Bearer forged"}, **kwargs)

    assert response.status_code == 401


@pytest.mark.parametrize("method,url,kwargs", PROTECTED)
def test_uses_the_token_uid_and_ignores_a_supplied_user_id(method, url, kwargs):
    firestore = MagicMock()
    document = firestore.collection.return_value.document
    document.return_value.get.return_value.exists = False
    items = document.return_value.collection.return_value
    items.document.return_value.get.return_value.exists = False
    document.return_value.collection.return_value.stream.return_value = []

    with patch.object(
        auth_service, "verify_firebase_token", return_value={"uid": "attacker", "email": "a@example.com"}
    ), patch.object(cases_service, "get_firestore_client", return_value=firestore), patch.object(
        chats_service, "get_firestore_client", return_value=firestore
    ), patch.object(
        drafts_service, "get_firestore_client", return_value=firestore
    ), patch.object(diary_service, "get_firestore_client", return_value=firestore), patch.object(profile_service, "get_firestore_client", return_value=firestore):
        response = client.request(method, url, headers={"Authorization": "Bearer ok"}, **kwargs)

    assert response.status_code == 200
    document.assert_called_once_with("attacker")


def test_upload_emails_the_token_address_not_a_supplied_one():
    method, url, kwargs = UPLOAD
    with patch.object(
        auth_service, "verify_firebase_token", return_value={"uid": "u", "email": "me@example.com"}
    ), patch.object(documents_service, "get_bucket"), patch.object(
        documents_service, "send_unique_id_email"
    ) as email:
        response = client.request(method, url, headers={"Authorization": "Bearer ok"}, **kwargs)

    assert response.status_code == 200
    assert email.call_args[0][0] == "me@example.com"


PUBLIC = {"/", "/api/auth/register", "/api/auth/login", "/api/auth/logout"}


def test_every_other_route_requires_sign_in():
    """Walks the whole API, so a new route can't be left open by accident."""
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        if path in PUBLIC:
            continue
        for method in methods:
            response = client.request(method.upper(), path)
            assert response.status_code == 401, f"{method.upper()} {path} is open"
            checked += 1
    assert checked >= 20
