"""Road network graph for SafeRoute.

The city map is a graph: intersections are nodes, roads are edges with a distance (km).
This module loads the map from JSON and decides how "expensive" each road is right now.
"""
import json
from functools import lru_cache
from pathlib import Path

# Extra cost per incident type, as a fraction of the road's distance.
# Example: an accident (1.0) doubles the cost of a road. Closures are handled separately.
PENALTIES = {"accident": 1.0, "obstruction": 0.5, "congestion": 0.3}

# Project root = the folder above app/, so the data path works from any working folder.
PROJECT_ROOT = Path(__file__).parent.parent


def load_graph(path: str = "data/sample_graph.json") -> dict:
    """Read the map file and return {"nodes": {id: node}, "roads": {id: road}}."""
    file_path = Path(path)
    if not file_path.is_absolute():
        file_path = PROJECT_ROOT / file_path

    with open(file_path, encoding="utf-8") as f:
        data = json.load(f)

    # Index nodes and roads by id so lookups are instant.
    nodes = {node["id"]: node for node in data["nodes"]}
    roads = {}
    for road in data["roads"]:
        # Validate the data so a broken map fails early with a clear message.
        if road["from"] not in nodes or road["to"] not in nodes:
            raise ValueError(f"Road {road['id']} points to a missing node")
        if road["distance"] <= 0:
            raise ValueError(f"Road {road['id']} must have a positive distance")
        roads[road["id"]] = road

    return {"nodes": nodes, "roads": roads}


@lru_cache
def get_graph() -> dict:
    """The default map, loaded once and then reused (cached)."""
    return load_graph()


def road_cost(road: dict, incidents: list[dict]) -> float | None:
    """Cost of driving this road now: distance x (1 + sum of penalties).

    Only ACTIVE incidents on THIS road count. Any closure makes the road
    impassable, which we signal by returning None.
    """
    total_penalty = 0.0
    for incident in incidents:
        if incident["status"] != "active" or incident["road_id"] != road["id"]:
            continue  # resolved, or on another road: ignore it
        if incident["type"] == "closure":
            return None  # road is closed, Dijkstra must skip it
        total_penalty += PENALTIES[incident["type"]]
    return road["distance"] * (1 + total_penalty)
