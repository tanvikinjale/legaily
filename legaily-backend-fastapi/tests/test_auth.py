"""Tests for the migrated auth endpoints (app/auth/*) — see migration/plan.md §2, §4.

All Firebase/network boundaries are mocked (app.auth.service._identity_toolkit_call,
app.auth.service._verified_user, app.auth.service.verify_firebase_token) so this
suite never makes a real network call and never needs real GCP/Firebase
credentials configured — it must be runnable in a plain checkout.

Each test asserts the exact status code and JSON body shape
legaily-backend-node/controllers/authController.js produces, per
migration/node-backend-inventory.md's route inventory, since the whole
point of this migration step is "frontend needs no changes yet".
"""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.auth import service
from app.main import app

client = TestClient(app)


# --- POST /api/auth/register -------------------------------------------------

def test_register_success_matches_node_shape():
    with patch.object(
        service, "_identity_toolkit_call", return_value={"idToken": "fake-id-token"}
    ), patch.object(
        service,
        "_verified_user",
        return_value={"uid": "abc123", "email": "new@example.com", "emailVerified": False},
    ):
        response = client.post(
            "/api/auth/register", json={"email": "new@example.com", "password": "hunter2"}
        )

    assert response.status_code == 201
    assert response.json() == {
        "message": "User registered successfully",
        "user": {"uid": "abc123", "email": "new@example.com", "emailVerified": False},
    }


def test_register_missing_password_returns_400_like_node():
    response = client.post("/api/auth/register", json={"email": "new@example.com"})

    assert response.status_code == 400
    assert response.json() == {"error": "Email and password are required"}


def test_register_missing_email_returns_400_like_node():
    response = client.post("/api/auth/register", json={"password": "hunter2"})

    assert response.status_code == 400
    assert response.json() == {"error": "Email and password are required"}


def test_register_empty_string_email_returns_400_like_node():
    # Node's `!email` check treats "" the same as a missing key.
    response = client.post("/api/auth/register", json={"email": "", "password": "hunter2"})

    assert response.status_code == 400
    assert response.json() == {"error": "Email and password are required"}


def test_register_email_already_in_use_returns_500_like_node():
    with patch.object(
        service, "_identity_toolkit_call", side_effect=service._IdentityToolkitError("EMAIL_EXISTS")
    ):
        response = client.post(
            "/api/auth/register", json={"email": "taken@example.com", "password": "hunter2"}
        )

    assert response.status_code == 500
    assert response.json() == {"error": "Firebase: Error (auth/email-already-in-use)."}


# --- POST /api/auth/login -----------------------------------------------------

def test_login_success_matches_node_shape():
    with patch.object(
        service, "_identity_toolkit_call", return_value={"idToken": "fake-id-token"}
    ), patch.object(
        service,
        "_verified_user",
        return_value={"uid": "abc123", "email": "user@example.com", "emailVerified": True},
    ):
        response = client.post(
            "/api/auth/login", json={"email": "user@example.com", "password": "hunter2"}
        )

    assert response.status_code == 200
    assert response.json() == {
        "message": "User logged in successfully",
        "user": {"uid": "abc123", "email": "user@example.com", "emailVerified": True},
    }


def test_login_wrong_password_returns_401_like_node():
    with patch.object(
        service, "_identity_toolkit_call", side_effect=service._IdentityToolkitError("INVALID_PASSWORD")
    ):
        response = client.post(
            "/api/auth/login", json={"email": "user@example.com", "password": "wrong"}
        )

    # Node collapses every failure reason into the same generic 401 —
    # asserting that collapse happens here too, not the underlying code.
    assert response.status_code == 401
    assert response.json() == {"error": "Invalid credentials"}


def test_login_missing_fields_returns_400_like_node():
    response = client.post("/api/auth/login", json={})

    assert response.status_code == 400
    assert response.json() == {"error": "Email and password are required"}


# --- POST /api/auth/logout -----------------------------------------------------

def test_logout_always_succeeds_like_node():
    response = client.post("/api/auth/logout")

    assert response.status_code == 200
    assert response.json() == {"message": "User logged out successfully"}


# --- GET /api/auth/getuser ------------------------------------------------------

def test_getuser_without_authorization_header_returns_401_like_node():
    response = client.get("/api/auth/getuser")

    assert response.status_code == 401
    assert response.json() == {"error": "User not authenticated"}


def test_getuser_with_malformed_authorization_header_returns_401():
    response = client.get("/api/auth/getuser", headers={"Authorization": "not-a-bearer-token"})

    assert response.status_code == 401
    assert response.json() == {"error": "User not authenticated"}


def test_getuser_with_invalid_token_returns_401():
    with patch.object(service, "verify_firebase_token", return_value=None):
        response = client.get("/api/auth/getuser", headers={"Authorization": "Bearer bad-token"})

    assert response.status_code == 401
    assert response.json() == {"error": "User not authenticated"}


def test_getuser_with_valid_token_matches_node_shape():
    with patch.object(
        service,
        "verify_firebase_token",
        return_value={"uid": "abc123", "email": "user@example.com", "emailVerified": True},
    ):
        response = client.get("/api/auth/getuser", headers={"Authorization": "Bearer good-token"})

    assert response.status_code == 200
    assert response.json() == {"userId": "abc123", "email": "user@example.com", "emailVerified": True}


@pytest.mark.parametrize(
    "error,status",
    [
        (service.firebase_auth.InvalidIdTokenError("forged"), 401),
        (service.firebase_auth.ExpiredIdTokenError("old", None), 401),
        # Server-side faults must not look like the user being signed out.
        (ValueError("A project ID is required to access the auth service."), 503),
        (service.firebase_auth.CertificateFetchError("no network", None), 503),
    ],
)
def test_a_bad_token_is_401_but_a_broken_server_is_503(error, status):
    with patch.object(service, "get_firebase_app"), patch.object(
        service.firebase_auth, "verify_id_token", side_effect=error
    ):
        response = client.get("/api/auth/getuser", headers={"Authorization": "Bearer t"})

    assert response.status_code == status
