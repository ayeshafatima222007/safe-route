"""SafeRoute API: the FastAPI app that wires everything together.

- /incidents  -> report, list and resolve incidents (app/incidents.py)
- /graph      -> the whole map with live incidents on each road
- /route      -> best route right now, computed by our Dijkstra (app/routing.py)
Swagger UI at /docs is our demo interface.
"""
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from app.graph import get_graph
from app.incidents import get_active_incidents, router as incidents_router
from app.models import GraphResponse, RouteResponse
from app.routing import NodeNotFoundError, NoPathError, find_route

app = FastAPI(
    title="SafeRoute API",
    description="Emergency route intelligence engine: shortest routes that avoid reported incidents.",
    version="1.0",
)

# Incident endpoints live in their own file; plug them into the app here.
app.include_router(incidents_router)


@app.get("/", include_in_schema=False)
def root() -> FileResponse:
    """The visual map page (static/index.html). It only calls our own API."""
    return FileResponse(Path(__file__).parent.parent / "static" / "index.html")


@app.get("/graph", response_model=GraphResponse, response_model_by_alias=True, tags=["Graph"])
def get_map() -> GraphResponse:
    """Every node and every road, each road with its currently active incidents."""
    graph = get_graph()
    active = get_active_incidents()  # read live, so the map is always up to date

    roads = []
    for road in graph["roads"].values():
        # Attach only the active incidents that sit on this road.
        on_road = [i for i in active if i["road_id"] == road["id"]]
        roads.append({**road, "active_incidents": on_road})

    # by_alias (above) makes each road show "from" in JSON instead of "from_".
    return GraphResponse(nodes=list(graph["nodes"].values()), roads=roads)


@app.get("/route", response_model=RouteResponse, tags=["Routing"])
def get_route(origin: str, destination: str, alternatives: bool = False) -> dict:
    """Cheapest route from origin to destination given the incidents active right now.

    Cost of a road = distance x (1 + sum of incident penalties); closed roads are skipped.
    """
    try:
        # Incidents are read on every request, so the route recalculates dynamically.
        return find_route(get_graph(), origin, destination, get_active_incidents(), alternatives)
    except NodeNotFoundError as error:
        # User asked for a node that is not on the map -> 404, not a crash.
        raise HTTPException(status_code=404, detail=str(error))
    except NoPathError as error:
        # Closures cut off every path -> 404 with the reason.
        raise HTTPException(status_code=404, detail=str(error))
