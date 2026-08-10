"""Test for the root health-check route — migrated from server.js's inline
GET / handler.
"""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_matches_node_shape():
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"status": "success", "message": "Welcome to the Legaily Backend"}
