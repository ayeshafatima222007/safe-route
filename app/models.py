"""Pydantic schemas shared by the whole API (request bodies and responses).

FastAPI uses these to validate input (bad input -> 422 automatically)
and to show clean examples in Swagger at /docs.
"""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# The only incident types we accept. Anything else is rejected with 422.
IncidentType = Literal["closure", "accident", "obstruction", "congestion"]


class IncidentCreate(BaseModel):
    """What a user sends to report an incident (POST /incidents)."""

    # Example shown in Swagger so judges can click "Try it out" straight away.
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"road_id": "R2", "type": "accident", "description": "Two cars collided"}]
        }
    )

    road_id: str
    type: IncidentType
    description: str = Field("", max_length=200)


class IncidentUpdate(BaseModel):
    """What a user sends to change an incident's status (PATCH /incidents/{id})."""

    status: Literal["active", "resolved"]


class Incident(BaseModel):
    """An incident as stored in memory and returned by the API."""

    id: int
    road_id: str
    type: IncidentType
    description: str
    status: str
    created_at: datetime


class Node(BaseModel):
    """An intersection on the map. x/y are only for drawing."""

    id: str
    name: str
    x: float
    y: float


class Road(BaseModel):
    """A two-way road between two nodes, with its current active incidents."""

    # "from" is a Python keyword, so the field is called from_ but shows as "from" in JSON.
    model_config = ConfigDict(populate_by_name=True)

    id: str
    from_: str = Field(alias="from")
    to: str
    distance: float
    active_incidents: list[Incident] = []


class GraphResponse(BaseModel):
    """The whole map: GET /graph."""

    nodes: list[Node]
    roads: list[Road]


class RouteAlternative(BaseModel):
    """The second-best route (stretch feature)."""

    path: list[str]
    roads: list[str]
    total_distance: float
    total_cost: float


class RouteResponse(BaseModel):
    """The answer to GET /route."""

    origin: str
    destination: str
    path: list[str]
    roads: list[str]
    total_distance: float
    total_cost: float
    incidents_on_route: list[int]
    incidents_avoided: list[int]
    alternative: RouteAlternative | None = None
