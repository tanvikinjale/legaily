"""Tests for /api/profile — display name and self-declared role.

Firestore is mocked; no credentials needed.
"""
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.profile import service
from app.profile.schemas import MAX_NAME_LENGTH, ROLES

client = TestClient(app)


def _mock_firestore(existing=None, exists=True):
    doc_ref = MagicMock()
    snapshot = MagicMock()
    snapshot.exists = exists
    snapshot.to_dict.return_value = existing or {}
    doc_ref.get.return_value = snapshot

    firestore = MagicMock()
    firestore.collection.return_value.document.return_value = doc_ref
    return firestore, doc_ref


# --- GET /api/profile ------------------------------------------------------

def test_read_returns_the_saved_profile():
    firestore, _ = _mock_firestore({"displayName": "A. Kinjale", "role": "Advocate"})

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.get("/api/profile", params={"userId": "user123"})

    assert response.status_code == 200
    assert response.json() == {
        "userId": "user123",
        "displayName": "A. Kinjale",
        "role": "Advocate",
    }
    firestore.collection.assert_called_once_with("profiles")
    firestore.collection.return_value.document.assert_called_once_with("user123")


def test_read_returns_an_empty_shape_when_none_saved_yet():
    """Never having set a profile is not an error — the form needs something
    to render without special-casing a 404."""
    firestore, _ = _mock_firestore(exists=False)

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.get("/api/profile", params={"userId": "newuser"})

    assert response.status_code == 200
    assert response.json() == {"userId": "newuser", "displayName": "", "role": ""}


def test_read_requires_a_user_id():
    response = client.get("/api/profile")

    assert response.status_code == 400
    assert response.json() == {"error": "User ID is required."}


# --- PUT /api/profile ------------------------------------------------------

def test_save_writes_one_document_per_user():
    """A profile is a single record, so overwriting the document is right
    here — unlike saved cases or templates, which are lists."""
    firestore, doc_ref = _mock_firestore()

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.put(
            "/api/profile",
            json={"userId": "user123", "displayName": "  A. Kinjale  ", "role": "Advocate"},
        )

    assert response.status_code == 200
    # Whitespace is stripped before storing.
    assert response.json()["displayName"] == "A. Kinjale"
    doc_ref.set.assert_called_once_with(
        {"displayName": "A. Kinjale", "role": "Advocate"}
    )


def test_save_allows_clearing_both_fields():
    firestore, doc_ref = _mock_firestore()

    with patch.object(service, "get_firestore_client", return_value=firestore):
        response = client.put(
            "/api/profile", json={"userId": "user123", "displayName": "", "role": ""}
        )

    assert response.status_code == 200
    doc_ref.set.assert_called_once_with({"displayName": "", "role": ""})


def test_save_rejects_an_unknown_role():
    """Keeps the field groupable instead of collecting free text."""
    response = client.put(
        "/api/profile",
        json={"userId": "user123", "displayName": "X", "role": "Supreme Overlord"},
    )

    assert response.status_code == 400
    assert response.json() == {"error": "That is not a valid role."}


def test_save_rejects_an_overlong_display_name():
    response = client.put(
        "/api/profile",
        json={"userId": "user123", "displayName": "x" * (MAX_NAME_LENGTH + 1)},
    )

    assert response.status_code == 400
    assert "characters or fewer" in response.json()["error"]


def test_save_requires_a_user_id():
    response = client.put("/api/profile", json={"displayName": "X"})

    assert response.status_code == 422  # userId is a required field


# --- GET /api/profile/roles ------------------------------------------------

def test_roles_endpoint_serves_the_same_list_the_validation_uses():
    """The dropdown reads this, so the two cannot drift apart."""
    response = client.get("/api/profile/roles")

    assert response.status_code == 200
    assert response.json() == ROLES
    assert "Advocate" in response.json()


def test_roles_route_is_not_shadowed_by_the_profile_route():
    with patch.object(service, "get_firestore_client") as mock_db:
        client.get("/api/profile/roles")

    mock_db.assert_not_called()
