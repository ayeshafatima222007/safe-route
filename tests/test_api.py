"""End-to-end tests for the SafeRoute API: the full demo story over HTTP."""
import pytest
from fastapi.testclient import TestClient

from app.incidents import reset_store
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_store():
    """Start every test with no incidents."""
    reset_store()
    yield
    reset_store()


def route_a_to_f() -> dict:
    response = client.get("/route", params={"origin": "A", "destination": "F"})
    assert response.status_code == 200
    return response.json()


def test_demo_story():
    # 1. No incidents: the plain shortest route.
    route = route_a_to_f()
    assert route["path"] == ["A", "B", "C", "F"]
    assert route["total_cost"] == 6.0

    # 2. Accident on R2 (B-C): route moves to A-D-E-F.
    accident = client.post("/incidents", json={"road_id": "R2", "type": "accident",
                                               "description": "Two cars collided"})
    assert accident.status_code == 201
    route = route_a_to_f()
    assert route["path"] == ["A", "D", "E", "F"]
    assert route["total_cost"] == 6.5
    assert accident.json()["id"] in route["incidents_avoided"]

    # 3. Closure on R5 (D-E): route changes again to A-B-E-F.
    closure = client.post("/incidents", json={"road_id": "R5", "type": "closure",
                                              "description": "Bridge closed"})
    assert closure.status_code == 201
    route = route_a_to_f()
    assert route["path"] == ["A", "B", "E", "F"]
    assert route["total_cost"] == 7.0

    # 4. Resolve both: the original route comes back.
    for incident in (accident, closure):
        resolved = client.patch(f"/incidents/{incident.json()['id']}", json={"status": "resolved"})
        assert resolved.status_code == 200
    route = route_a_to_f()
    assert route["path"] == ["A", "B", "C", "F"]
    assert route["total_cost"] == 6.0


def test_unknown_node_is_404():
    response = client.get("/route", params={"origin": "A", "destination": "Z"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Unknown node: Z"}


def test_no_path_is_404_with_reason():
    # Close every road into F.
    for road_id in ("R3", "R6", "R9", "R15", "R17"):
        client.post("/incidents", json={"road_id": road_id, "type": "closure"})
    response = client.get("/route", params={"origin": "A", "destination": "F"})
    assert response.status_code == 404
    assert "blocked by closures" in response.json()["detail"]


def test_missing_query_param_is_422():
    assert client.get("/route", params={"origin": "A"}).status_code == 422


def test_graph_has_all_nodes_and_roads():
    client.post("/incidents", json={"road_id": "R2", "type": "accident"})
    response = client.get("/graph")
    assert response.status_code == 200
    body = response.json()
    assert len(body["nodes"]) == 10
    assert len(body["roads"]) == 17
    r2 = next(road for road in body["roads"] if road["id"] == "R2")
    assert "from" in r2  # alias, not "from_"
    assert len(r2["active_incidents"]) == 1


def test_root_serves_map_page():
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "SafeRoute" in response.text
