"""Incidents API for SafeRoute: report, list and resolve road incidents.

Incidents live in memory (a plain dict), so they reset when the server restarts.
Every /route request reads the current active incidents, which is how routes
update as soon as an incident is reported or resolved.
"""
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException

from app.graph import get_graph
from app.models import Incident, IncidentCreate, IncidentUpdate

router = APIRouter(prefix="/incidents", tags=["Incidents"])

# In-memory store: incident id -> incident dict. Ids start at 1.
_incidents: dict[int, dict] = {}
_next_id = 1


def get_active_incidents() -> list[dict]:
    """All incidents that are still active (used by routing and /graph)."""
    return [incident for incident in _incidents.values() if incident["status"] == "active"]


def reset_store() -> None:
    """Empty the store and restart ids at 1 (used by tests)."""
    global _next_id
    _incidents.clear()
    _next_id = 1


def _reject_duplicate(road_id: str, type: str, ignore_id: int | None = None) -> None:
    """409 if an ACTIVE incident of this type is already on this road.

    Different types on one road are fine (they add up), and once the first one
    is resolved the same type can be reported again.
    """
    for incident in _incidents.values():
        if (incident["status"] == "active" and incident["road_id"] == road_id
                and incident["type"] == type and incident["id"] != ignore_id):
            raise HTTPException(
                status_code=409,
                detail=f"A {type} on {road_id} is already reported (incident #{incident['id']}). "
                       f"Resolve it first to report a new one.",
            )


@router.post("", response_model=Incident, status_code=201,
             responses={409: {"description": "Same incident type already active on this road"}})
def create_incident(body: IncidentCreate) -> dict:
    """Report a new incident on a road. It starts as "active"."""
    global _next_id
    # The road must exist on the map, otherwise 404 with a clear message.
    if body.road_id not in get_graph()["roads"]:
        raise HTTPException(status_code=404, detail=f"Unknown road: {body.road_id}")

    # No duplicates: the same type already active on this road would count twice in the cost.
    _reject_duplicate(body.road_id, body.type)

    incident = {
        "id": _next_id,
        "road_id": body.road_id,
        "type": body.type,
        "description": body.description,
        "status": "active",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _incidents[_next_id] = incident
    _next_id += 1
    return incident


@router.get("", response_model=list[Incident])
def list_incidents(status: Literal["active", "resolved", "all"] = "active") -> list[dict]:
    """List incidents. By default only active ones; use status=all to see everything."""
    if status == "all":
        return list(_incidents.values())
    return [incident for incident in _incidents.values() if incident["status"] == status]


@router.patch("/{incident_id}", response_model=Incident)
def update_incident(incident_id: int, body: IncidentUpdate) -> dict:
    """Change an incident's status, e.g. mark it "resolved" so routes stop avoiding it."""
    incident = _incidents.get(incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")
    # Re-activating must not create a duplicate either.
    if body.status == "active" and incident["status"] != "active":
        _reject_duplicate(incident["road_id"], incident["type"], ignore_id=incident_id)
    incident["status"] = body.status
    return incident
