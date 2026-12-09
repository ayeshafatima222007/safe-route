"""Tests for the incidents API (in-memory store)."""
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.incidents import get_active_incidents, reset_store, router

# A tiny app with only the incidents router, so these tests do not need main.py.
app = FastAPI()
app.include_router(router)
client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_store():
    """Start every test with an empty store and ids back at 1."""
    reset_store()
    yield
    reset_store()


def report(road_id="R2", type="accident", description="Two cars collided"):
    return client.post("/incidents", json={"road_id": road_id, "type": type, "description": description})


def test_create_returns_201_with_id_1_and_active():
    response = report()
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["road_id"] == "R2"
    assert body["type"] == "accident"
    assert body["description"] == "Two cars collided"
    assert body["status"] == "active"
    assert "created_at" in body
    # Ids keep counting up.
    assert report(road_id="R5", type="closure").json()["id"] == 2


def test_unknown_road_404():
    response = report(road_id="R99")
    assert response.status_code == 404
    assert response.json() == {"detail": "Unknown road: R99"}


def test_bad_type_422():
    response = report(type="meteor")
    assert response.status_code == 422


def test_description_too_long_422():
    response = report(description="x" * 201)
    assert response.status_code == 422


def test_list_returns_only_active_by_default():
    report(road_id="R2")
    report(road_id="R5", type="closure")
    client.patch("/incidents/2", json={"status": "resolved"})

    active = client.get("/incidents").json()
    assert [i["id"] for i in active] == [1]

    resolved = client.get("/incidents", params={"status": "resolved"}).json()
    assert [i["id"] for i in resolved] == [2]

    everything = client.get("/incidents", params={"status": "all"}).json()
    assert [i["id"] for i in everything] == [1, 2]


def test_list_bad_status_422():
    assert client.get("/incidents", params={"status": "maybe"}).status_code == 422


def test_resolve_then_list_is_empty():
    report()
    response = client.patch("/incidents/1", json={"status": "resolved"})
    assert response.status_code == 200
    assert response.json()["status"] == "resolved"
    assert client.get("/incidents").json() == []


def test_patch_unknown_id_404():
    response = client.patch("/incidents/99", json={"status": "resolved"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Incident 99 not found"}


def test_patch_bad_status_422():
    report()
    assert client.patch("/incidents/1", json={"status": "gone"}).status_code == 422


def test_get_active_incidents_matches():
    report(road_id="R2")
    report(road_id="R5", type="closure")
    client.patch("/incidents/1", json={"status": "resolved"})

    active = get_active_incidents()
    assert len(active) == 1
    assert active[0]["id"] == 2
    assert active[0]["road_id"] == "R5"
    assert active[0]["type"] == "closure"
    # Same data the API returns.
    assert [i["id"] for i in client.get("/incidents").json()] == [2]


def test_reset_store_restarts_ids():
    report()
    reset_store()
    assert get_active_incidents() == []
    assert report().json()["id"] == 1


def test_duplicate_active_incident_rejected_409():
    first = report(road_id="R2", type="accident")
    assert first.status_code == 201
    duplicate = report(road_id="R2", type="accident", description="Same crash again")
    assert duplicate.status_code == 409
    assert "#1" in duplicate.json()["detail"]
    # Only one active incident is stored, so the road is not penalised twice.
    assert len(get_active_incidents()) == 1


def test_different_type_or_road_still_allowed():
    assert report(road_id="R2", type="accident").status_code == 201
    assert report(road_id="R2", type="obstruction").status_code == 201
    assert report(road_id="R3", type="accident").status_code == 201


def test_can_report_again_after_resolving():
    report(road_id="R2", type="accident")
    client.patch("/incidents/1", json={"status": "resolved"})
    again = report(road_id="R2", type="accident")
    assert again.status_code == 201
    # Re-activating the old one now would duplicate the new one -> 409.
    assert client.patch("/incidents/1", json={"status": "active"}).status_code == 409
