"""The advocate's diary (/api/diary)."""
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.diary import service
from app.main import app

pytestmark = pytest.mark.usefixtures("signed_in")
client = TestClient(app)


class FakeDocument:
    def __init__(self):
        self.data = None

    def get(self, transaction=None):
        snapshot = MagicMock(exists=self.data is not None)
        snapshot.to_dict.return_value = self.data
        return snapshot


class FakeTransaction:
    def set(self, document, data):
        document.data = data


def write(document, revision, notes=""):
    return service._write(FakeTransaction(), document, {"id": "m1", "notes": notes}, revision)


def test_an_old_page_cannot_overwrite_a_newer_change():
    document = FakeDocument()
    assert write(document, 0, "first")["revision"] == 1
    assert write(document, 1, "second")["revision"] == 2

    assert write(document, 1, "stale") is None
    assert document.data["notes"] == "second"


def test_the_same_save_can_be_sent_twice():
    document = FakeDocument()
    write(document, 0, "same")

    assert write(document, 0, "same")["revision"] == 1


def test_saving_does_not_bring_back_a_deleted_matter():
    assert write(FakeDocument(), 2) is None


HEARING = {"id": "aaaaa", "date": "2026-12-28"}


def test_hearings_are_stored_in_date_order():
    earlier = {"id": "bbbbb", "date": "2026-12-01", "outcome": "Adjourned"}
    with patch.object(service, "get_firestore_client"), patch.object(
        service, "_write", side_effect=lambda t, d, matter, revision: {**matter, "revision": 1}
    ):
        response = client.put(
            "/api/diary/m1", json={"matter_no": "CS 1/2026", "hearings": [HEARING, earlier]}
        )

    assert response.status_code == 200
    assert [h["id"] for h in response.json()["hearings"]] == ["bbbbb", "aaaaa"]


def test_a_conflict_is_reported():
    with patch.object(service, "get_firestore_client"), patch.object(service, "_write", return_value=None):
        response = client.put("/api/diary/m1", json={"matter_no": "CS 1", "hearings": [HEARING]})

    assert response.status_code == 409
    assert "somewhere else" in response.json()["error"]


@pytest.mark.parametrize(
    "change",
    [
        {"matter_no": ""},
        {"hearings": []},
        {"hearings": [{**HEARING, "date": "2026-02-30"}]},
        {"hearings": [{**HEARING, "date": "28-12-2026"}]},
        {"hearings": [{**HEARING, "time": "25:00"}]},
        {"hearings": [{**HEARING, "id": "NOT-ok"}]},
    ],
)
def test_bad_matters_are_refused(change):
    body = {"matter_no": "CS 1", "hearings": [HEARING], **change}

    assert client.put("/api/diary/m1", json=body).status_code == 422


def test_listing_failure_is_a_500_not_an_empty_diary():
    with patch.object(service, "get_firestore_client", side_effect=RuntimeError("down")):
        assert client.get("/api/diary").status_code == 500
