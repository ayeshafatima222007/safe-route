# SafeRoute - Emergency Route Intelligence Engine

**Team VORTEX** (Luqman, Ayesha, Uswa) - CloudForge AI Hackathon '26, Round 1

SafeRoute finds the best route for an emergency vehicle across a city road network. The city is a
graph: intersections are nodes and roads are edges with a distance. People report incidents
(accidents, obstructions, congestion, closures) on roads. Each incident makes its road more
expensive to use, and a closure removes the road completely. Our own Dijkstra's algorithm then finds
the cheapest path. Every route request reads the incidents as they are right now, so the
recommended route changes the moment an incident is reported or resolved.

It comes with a **map page** at `/` (draw the network, plan routes, report and resolve incidents)
and full **Swagger API docs** at `/docs`.

## Features

| Problem statement | How SafeRoute does it | Where |
|---|---|---|
| Road network as a graph from sample data | 10 intersections (A-J) and 17 two-way roads (R1-R17) loaded from JSON | `app/graph.py`, `data/sample_graph.json` |
| Incident ingestion | `POST /incidents` accepts `closure`, `accident`, `obstruction`, `congestion` | `app/incidents.py` |
| Route calculation with a shortest-path algorithm | Hand-written Dijkstra with a `heapq` priority queue (no networkx) | `app/routing.py` |
| Route cost with incident penalties | `distance x (1 + sum of penalties)`; closure = impassable | `app/graph.py` |
| Dynamic recalculation | Every `/route` call uses the live incidents; resolve with `PATCH` and the route comes back | `app/main.py` |
| APIs to submit incidents and request routes | FastAPI REST endpoints (table below) | `app/main.py`, `app/incidents.py` |
| Nice to have: alternative routes | `alternatives=true` returns a second-best route | `app/routing.py` |
| Nice to have: incident status updates | `PATCH /incidents/{id}` marks an incident `resolved` | `app/incidents.py` |
| Nice to have: Swagger docs | Interactive docs with ready examples at `/docs` | FastAPI |
| Nice to have: unit tests and architecture diagram | 33 pytest tests; Mermaid diagram below | `tests/` |
| Extra: visual UI | Map page: route highlighting, click a road to report, one-click resolve | `static/index.html` |

## Tech stack

Python 3.10+, FastAPI, Uvicorn, Pydantic v2, pytest, httpx. The UI is one plain HTML/JavaScript
file with an SVG map (no frontend framework). No database: incidents are kept in memory.

## Build and run

You need **Python 3.10 or newer** and **git**.

### Windows (PowerShell or Command Prompt)
```
git clone https://github.com/Uswa-Nawaz/vortex.git
cd vortex
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
If PowerShell blocks `activate`, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then try again.

### Mac / Linux
```
git clone https://github.com/Uswa-Nawaz/vortex.git
cd vortex
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Open it
- **Map UI:** http://127.0.0.1:8000/
- **Swagger API docs:** http://127.0.0.1:8000/docs (click an endpoint, then "Try it out" and "Execute")

Stop the server with `Ctrl+C`. Restarting the server clears all incidents.

### Run the tests
```
python -m pytest -v
```
- `tests/test_routing.py` - cost rule and Dijkstra (13 tests)
- `tests/test_incidents.py` - incidents API, including duplicate reports (14 tests)
- `tests/test_api.py` - the full demo story end to end over HTTP, plus the UI page (6 tests)

## How it works

1. **Graph.** `data/sample_graph.json` holds the nodes (A = Fire Station, F = City Hospital, ...)
   and roads with distances in km. `app/graph.py` loads it once and validates it.
2. **Incidents.** Stored in memory. Each has a road, a type, a description and a status
   (`active` or `resolved`). Only active incidents affect routing.
3. **Cost rule.** For each road:

   ```
   road cost = distance x (1 + sum of penalties of its ACTIVE incidents)
   ```

   | Incident type | Penalty | Cost of a 2 km road |
   |---|---|---|
   | `accident` | 1.0 | 4.0 |
   | `obstruction` | 0.5 | 3.0 |
   | `congestion` | 0.3 | 2.6 |
   | `closure` | - | road is **impassable** |

   Penalties add up: an accident plus an obstruction makes a road cost distance x 2.5.
4. **Dijkstra.** `app/routing.py` always expands the cheapest unfinished intersection first, so the
   first time it reaches the destination it has the cheapest route. Closed roads are left out.
5. **Response.** Path, roads used, total distance, total cost, incidents on the route, and
   incidents avoided (active incidents on the plain shortest path that the route steers around).
   With `alternatives=true`, it also returns a second-best route.

## Architecture

```mermaid
flowchart LR
    UI["Map UI<br/>static/index.html"] --> Main
    Client["Swagger /docs or cURL"] --> Main["FastAPI app<br/>app/main.py<br/>/, /graph, /route"]
    Main --> Routing["app/routing.py<br/>Dijkstra, find_route"]
    Main --> Incidents["app/incidents.py<br/>/incidents API, in-memory store"]
    Routing --> Graph["app/graph.py<br/>load_graph, road_cost, PENALTIES"]
    Incidents --> Graph
    Graph --> Data[("data/sample_graph.json")]
```

## API endpoints

| Method | Path | Input | Success | Errors |
|---|---|---|---|---|
| GET | `/` | - | map UI (HTML) | - |
| GET | `/graph` | - | all nodes and roads, each road with its active incidents | - |
| GET | `/route` | `origin`, `destination`, `alternatives` (bool, default false) | route | 404 unknown node, 404 no path, 422 missing param |
| POST | `/incidents` | `{"road_id", "type", "description"}` | 201 incident | 404 unknown road, 409 same type already active on that road, 422 bad type |
| GET | `/incidents` | `status` = `active` (default), `resolved` or `all` | list of incidents | 422 |
| PATCH | `/incidents/{id}` | `{"status": "resolved"}` | updated incident | 404 unknown id, 409 re-activating would duplicate, 422 |

Errors always look like `{"detail": "message"}`.

Example `/route` response:
```json
{"origin": "A", "destination": "F", "path": ["A", "D", "E", "F"], "roads": ["R4", "R5", "R6"],
 "total_distance": 6.5, "total_cost": 6.5, "incidents_on_route": [], "incidents_avoided": [1],
 "alternative": null}
```

## Demo with cURL (sample data)

Start the server first. The steps go from the Fire Station (A) to the City Hospital (F).

**Mac / Linux**
```bash
# 1. No incidents: A-B-C-F, cost 6.0
curl "http://127.0.0.1:8000/route?origin=A&destination=F"

# 2. Accident on R2 (B-C): route becomes A-D-E-F, cost 6.5
curl -X POST http://127.0.0.1:8000/incidents -H 'Content-Type: application/json' \
  -d '{"road_id": "R2", "type": "accident", "description": "Two cars collided"}'
curl "http://127.0.0.1:8000/route?origin=A&destination=F"

# 3. Closure on R5 (D-E): route becomes A-B-E-F, cost 7.0
curl -X POST http://127.0.0.1:8000/incidents -H 'Content-Type: application/json' \
  -d '{"road_id": "R5", "type": "closure", "description": "Road works"}'
curl "http://127.0.0.1:8000/route?origin=A&destination=F"

# 4. Resolve both incidents: A-B-C-F comes back
curl -X PATCH http://127.0.0.1:8000/incidents/1 -H 'Content-Type: application/json' -d '{"status": "resolved"}'
curl -X PATCH http://127.0.0.1:8000/incidents/2 -H 'Content-Type: application/json' -d '{"status": "resolved"}'
curl "http://127.0.0.1:8000/route?origin=A&destination=F"
```

**Windows (Command Prompt)**
```
curl "http://127.0.0.1:8000/route?origin=A&destination=F"
curl -X POST "http://127.0.0.1:8000/incidents" -H "Content-Type: application/json" -d "{\"road_id\": \"R2\", \"type\": \"accident\", \"description\": \"Two cars collided\"}"
curl "http://127.0.0.1:8000/route?origin=A&destination=F"
curl -X POST "http://127.0.0.1:8000/incidents" -H "Content-Type: application/json" -d "{\"road_id\": \"R5\", \"type\": \"closure\", \"description\": \"Road works\"}"
curl "http://127.0.0.1:8000/route?origin=A&destination=F"
curl -X PATCH "http://127.0.0.1:8000/incidents/1" -H "Content-Type: application/json" -d "{\"status\": \"resolved\"}"
curl -X PATCH "http://127.0.0.1:8000/incidents/2" -H "Content-Type: application/json" -d "{\"status\": \"resolved\"}"
curl "http://127.0.0.1:8000/route?origin=A&destination=F"
```

**Windows (PowerShell)**
```powershell
Invoke-RestMethod "http://127.0.0.1:8000/route?origin=A&destination=F"
Invoke-RestMethod -Method Post "http://127.0.0.1:8000/incidents" -ContentType "application/json" -Body '{"road_id": "R2", "type": "accident", "description": "Two cars collided"}'
Invoke-RestMethod "http://127.0.0.1:8000/route?origin=A&destination=F"
```

Other useful calls: `/graph`, `/incidents?status=all`, `/route?origin=A&destination=F&alternatives=true`.

The same story works in the map UI: pick A and F, report an accident on R2, then a closure on R5,
then press Resolve on each.

## Edge cases handled

- **Unknown node** (`origin=Z`) -> 404 `Unknown node: Z`.
- **No possible path** (every road into the destination closed) -> 404
  `No route from A to F: all paths are blocked by closures`.
- **Origin equals destination** -> path `[origin]`, distance and cost 0.
- **Unknown road** when reporting -> 404 `Unknown road: R99`.
- **Duplicate report** (same type already active on the same road) -> 409
  `A accident on R2 is already reported (incident #1)...`, so one crash is never counted twice.
  A different type on the same road is still accepted, and the same type can be reported again once resolved.
- **Bad incident type, bad status, missing query parameter, description over 200 characters** -> 422.
- **Unknown incident id** on PATCH -> 404 `Incident 99 not found`.
- **Resolved incidents** are ignored; several incidents on one road add up.
- **Broken map data** (road to a missing node, distance <= 0) fails at load with a clear error.
- User mistakes never cause a 500.

## Project structure

```
vortex/
├── app/
│   ├── __init__.py
│   ├── main.py          # FastAPI app: serves the UI at /, plus /graph and /route
│   ├── graph.py         # loads the map, PENALTIES, road_cost
│   ├── routing.py       # hand-written Dijkstra, find_route, errors
│   ├── incidents.py     # /incidents API and in-memory store
│   └── models.py        # Pydantic request and response schemas
├── static/
│   └── index.html       # map UI (HTML, CSS, JavaScript, SVG)
├── data/
│   └── sample_graph.json  # 10 nodes, 17 roads
├── tests/
│   ├── test_routing.py
│   ├── test_incidents.py
│   └── test_api.py
├── requirements.txt     # fastapi, uvicorn[standard], pytest, httpx
└── README.md
```

## Limitations and next steps

- Incidents live in memory, so they reset when the server restarts. A database would keep them.
- Incidents do not expire on their own yet; they are cleared by resolving them.
- The map is the supplied sample network; a real deployment would load city map data.
