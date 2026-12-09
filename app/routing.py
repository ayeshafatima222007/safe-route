"""Route finding for SafeRoute: our own Dijkstra's algorithm (no networkx).

Dijkstra always expands the cheapest unfinished node first, so the first time we
reach the destination we have the cheapest possible route.
"""
import heapq

from app.graph import road_cost


class NodeNotFoundError(Exception):
    """Origin or destination is not a node on the map."""


class NoPathError(Exception):
    """Every possible route is blocked (by closures)."""


def _build_adjacency(graph: dict, incidents: list[dict], multipliers: dict | None = None) -> dict:
    """For each node, list (neighbour, road, cost) for every passable road.

    Roads are two-way, so each road is added in both directions.
    `multipliers` lets us make some roads more expensive (used for the alternative route).
    """
    adjacency = {node_id: [] for node_id in graph["nodes"]}
    for road in graph["roads"].values():
        cost = road_cost(road, incidents)
        if cost is None:
            continue  # closed road: leave it out of the graph completely
        if multipliers:
            cost *= multipliers.get(road["id"], 1)
        adjacency[road["from"]].append((road["to"], road, cost))
        adjacency[road["to"]].append((road["from"], road, cost))
    return adjacency


def _dijkstra(graph: dict, origin: str, destination: str, incidents: list[dict],
              multipliers: dict | None = None) -> tuple[list[str], list[dict]] | None:
    """Cheapest path from origin to destination as (node ids, road dicts), or None."""
    adjacency = _build_adjacency(graph, incidents, multipliers)

    # Step 1: best known cost to each node; the origin costs 0 to reach.
    best_cost = {origin: 0.0}
    # Step 2: remember how we reached each node: node -> (previous node, road used).
    came_from = {}
    # Step 3: a priority queue (min-heap) of (cost so far, node), cheapest first.
    queue = [(0.0, origin)]
    finished = set()

    while queue:
        # Step 4: take the cheapest node we have not finished yet.
        cost, node = heapq.heappop(queue)
        if node in finished:
            continue  # an older, more expensive entry for this node
        finished.add(node)
        if node == destination:
            break  # cheapest route to the destination found

        # Step 5: try every road out of this node; keep it if it is cheaper.
        for neighbour, road, road_price in adjacency[node]:
            new_cost = cost + road_price
            if neighbour not in best_cost or new_cost < best_cost[neighbour]:
                best_cost[neighbour] = new_cost
                came_from[neighbour] = (node, road)
                heapq.heappush(queue, (new_cost, neighbour))

    if destination not in finished:
        return None  # destination was never reached: every way is blocked

    # Step 6: walk backwards from the destination to rebuild the path.
    path, roads = [destination], []
    while path[-1] != origin:
        previous, road = came_from[path[-1]]
        roads.append(road)
        path.append(previous)
    path.reverse()
    roads.reverse()
    return path, roads


def _totals(roads: list[dict], incidents: list[dict]) -> tuple[float, float]:
    """Real total distance and total cost of a list of roads, rounded to 2 decimals."""
    distance = sum(road["distance"] for road in roads)
    cost = sum(road_cost(road, incidents) for road in roads)
    return round(distance, 2), round(cost, 2)


def find_route(graph: dict, origin: str, destination: str, incidents: list[dict],
               alternatives: bool = False) -> dict:
    """Best route from origin to destination given the current incidents."""
    # Check both ends exist, so the user gets a clear error.
    for node_id in (origin, destination):
        if node_id not in graph["nodes"]:
            raise NodeNotFoundError(f"Unknown node: {node_id}")

    # Same start and end: nothing to drive.
    if origin == destination:
        return {"origin": origin, "destination": destination, "path": [origin], "roads": [],
                "total_distance": 0.0, "total_cost": 0.0, "incidents_on_route": [],
                "incidents_avoided": [], "alternative": None}

    result = _dijkstra(graph, origin, destination, incidents)
    if result is None:
        raise NoPathError(f"No route from {origin} to {destination}: all paths are blocked by closures")
    path, roads = result
    total_distance, total_cost = _totals(roads, incidents)

    active = [i for i in incidents if i["status"] == "active"]
    route_road_ids = [road["id"] for road in roads]

    # Incidents we drive through on the chosen route.
    incidents_on_route = [i["id"] for i in active if i["road_id"] in route_road_ids]

    # Incidents avoided: those on the plain shortest-by-distance path (as if there were
    # no incidents) that our chosen route does not use.
    plain = _dijkstra(graph, origin, destination, [])
    plain_road_ids = [road["id"] for road in plain[1]] if plain else []
    incidents_avoided = [i["id"] for i in active
                         if i["road_id"] in plain_road_ids and i["road_id"] not in route_road_ids]

    # Stretch: a second-best route. Make the chosen roads 3x as expensive and search again.
    alternative = None
    if alternatives:
        alt = _dijkstra(graph, origin, destination, incidents,
                        multipliers={road_id: 3 for road_id in route_road_ids})
        if alt is not None and alt[0] != path:
            alt_distance, alt_cost = _totals(alt[1], incidents)
            alternative = {"path": alt[0], "roads": [road["id"] for road in alt[1]],
                           "total_distance": alt_distance, "total_cost": alt_cost}

    return {"origin": origin, "destination": destination, "path": path, "roads": route_road_ids,
            "total_distance": total_distance, "total_cost": total_cost,
            "incidents_on_route": incidents_on_route, "incidents_avoided": incidents_avoided,
            "alternative": alternative}
