"""Tests for the graph cost rule and our Dijkstra routing."""
import pytest

from app.graph import get_graph, road_cost
from app.routing import NodeNotFoundError, NoPathError, find_route


def incident(id, road_id, type, status="active"):
    """A plain incident dict, same shape as the API uses."""
    return {"id": id, "road_id": road_id, "type": type, "description": "",
            "status": status, "created_at": "2026-12-09T06:30:00+00:00"}


def test_graph_loads_10_nodes_17_roads():
    graph = get_graph()
    assert len(graph["nodes"]) == 10
    assert len(graph["roads"]) == 17


def test_no_incidents_shortest_route():
    route = find_route(get_graph(), "A", "F", [])
    assert route["path"] == ["A", "B", "C", "F"]
    assert route["roads"] == ["R1", "R2", "R3"]
    assert route["total_distance"] == 6.0
    assert route["total_cost"] == 6.0
    assert route["incidents_on_route"] == []
    assert route["incidents_avoided"] == []
    assert route["alternative"] is None


def test_accident_on_r2_reroutes():
    route = find_route(get_graph(), "A", "F", [incident(1, "R2", "accident")])
    assert route["path"] == ["A", "D", "E", "F"]
    assert route["total_cost"] == 6.5
    assert 1 in route["incidents_avoided"]
    assert route["incidents_on_route"] == []


def test_accident_and_closure_reroutes_again():
    incidents = [incident(1, "R2", "accident"), incident(2, "R5", "closure")]
    route = find_route(get_graph(), "A", "F", incidents)
    assert route["path"] == ["A", "B", "E", "F"]
    assert route["total_cost"] == 7.0


def test_resolved_incidents_are_ignored():
    incidents = [incident(1, "R2", "accident", "resolved"), incident(2, "R5", "closure", "resolved")]
    route = find_route(get_graph(), "A", "F", incidents)
    assert route["path"] == ["A", "B", "C", "F"]
    assert route["total_cost"] == 6.0
    assert route["incidents_avoided"] == []


def test_incident_on_route_is_reported():
    # Congestion on R1 is cheap enough that we still drive through it.
    # A-B-C costs 2.6 + 2.0 = 4.6, still cheaper than A-D-E-C (6.3).
    route = find_route(get_graph(), "A", "C", [incident(7, "R1", "congestion")])
    assert route["path"] == ["A", "B", "C"]
    assert route["total_distance"] == 4.0
    assert route["total_cost"] == 4.6
    assert route["incidents_on_route"] == [7]


def test_origin_equals_destination():
    route = find_route(get_graph(), "A", "A", [])
    assert route["path"] == ["A"]
    assert route["roads"] == []
    assert route["total_distance"] == 0
    assert route["total_cost"] == 0


def test_unknown_node_raises():
    with pytest.raises(NodeNotFoundError, match="Unknown node: Z"):
        find_route(get_graph(), "A", "Z", [])
    with pytest.raises(NodeNotFoundError, match="Unknown node: Z"):
        find_route(get_graph(), "Z", "A", [])


def test_all_roads_into_f_closed_raises():
    incidents = [incident(i, r, "closure") for i, r in enumerate(["R3", "R6", "R9", "R15", "R17"], 1)]
    with pytest.raises(NoPathError, match="No route from A to F: all paths are blocked by closures"):
        find_route(get_graph(), "A", "F", incidents)


def test_road_cost_congestion():
    road = {"id": "RX", "from": "A", "to": "B", "distance": 2.0}
    assert road_cost(road, [incident(1, "RX", "congestion")]) == pytest.approx(2.6)


def test_road_cost_accident_plus_obstruction():
    road = {"id": "RX", "from": "A", "to": "B", "distance": 4.0}
    incidents = [incident(1, "RX", "accident"), incident(2, "RX", "obstruction")]
    assert road_cost(road, incidents) == pytest.approx(4.0 * 2.5)


def test_road_cost_closure_and_other_roads():
    road = {"id": "RX", "from": "A", "to": "B", "distance": 2.0}
    assert road_cost(road, [incident(1, "RX", "closure")]) is None
    assert road_cost(road, [incident(1, "RY", "accident")]) == 2.0


def test_alternative_route():
    route = find_route(get_graph(), "A", "F", [], alternatives=True)
    alt = route["alternative"]
    assert alt is not None
    assert alt["path"] != route["path"]
    assert alt["total_cost"] >= route["total_cost"]
