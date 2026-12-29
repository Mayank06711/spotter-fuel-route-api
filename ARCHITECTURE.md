# Architecture

A map of the codebase: what each file is for, where each decision lives,
and the path a request takes through it.

---

## The shape of the problem

Two constraints pull against each other. The API must answer quickly and
call the routing service at most two or three times. But matching 8,151
fuel prices to a route needs coordinates, and the supplied CSV has none —
only strings like `I-44, EXIT 283 & US-69`.

So the work splits in two:

| | When | Cost |
|---|---|---|
| **Geocoding** | once, offline, committed to the repo | minutes, one time |
| **Route planning** | per request | one routing call, then local arithmetic |

Everything else follows from that split.

---

## Layers

The dependency arrow points inward. `domain/` imports nothing from Django,
`requests` or the database — which is why the optimizer can be tested
without a migration.

```
interfaces/   HTTP. Validate, delegate, present. No logic.
     |
application/  Orchestration. Knows ports, not implementations.
     |
domain/       The actual problem. Pure Python.
     ^
infrastructure/  Django ORM, HTTP clients, caches. Implements the ports.
```

---

## Where everything is

### The algorithm

| What | File | Function |
|---|---|---|
| **Fuel stop optimizer** | `backend/fuel/domain/optimizer.py` | `plan_fuel_stops` |
| Next-cheaper lookup (monotonic stack) | `backend/fuel/domain/optimizer.py` | `_next_cheaper_indices` |
| Distance along the route | `backend/fuel/domain/corridor.py` | `cumulative_miles` |
| Thin the polyline | `backend/fuel/domain/corridor.py` | `resample` |
| **Match stations to the route** | `backend/fuel/domain/corridor.py` | `project_stations` |
| Grid index for candidate narrowing | `backend/fuel/domain/corridor.py` | `build_cell_index` |
| Great-circle distance | `backend/fuel/domain/corridor.py` | `haversine_miles` |
| Polyline encode / decode | `backend/fuel/domain/polyline.py` | `encode`, `decode` |
| Entities (Station, FuelStop, RoutePlan) | `backend/fuel/domain/entities.py` | — |
| US state list, Earth radius | `backend/fuel/domain/constants.py` | — |

### Orchestration

| What | File | Function |
|---|---|---|
| **The use case** | `backend/fuel/application/plan_route.py` | `PlanRouteUseCase.execute` |
| Station projection step | `backend/fuel/application/plan_route.py` | `PlanRouteUseCase._candidates` |
| Endpoint resolution + call counting | `backend/fuel/application/plan_route.py` | `PlanRouteUseCase._resolve` |
| Port definitions | `backend/fuel/application/ports.py` | — |

### Outside world

| What | File | Class |
|---|---|---|
| OSRM client (default) | `backend/fuel/infrastructure/providers/osrm.py` | `OSRMRouter` |
| OpenRouteService client | `backend/fuel/infrastructure/providers/ors.py` | `ORSRouter` |
| Geocoder | `backend/fuel/infrastructure/providers/nominatim.py` | `NominatimGeocoder` |
| Provider selection | `backend/fuel/infrastructure/providers/__init__.py` | `get_router`, `get_geocoder` |
| Route / geocode caching | `backend/fuel/infrastructure/providers/caching.py` | `CachedRouter`, `CachedGeocoder` |
| In-memory station arrays | `backend/fuel/infrastructure/station_index.py` | `StationIndex` |
| Database models | `backend/fuel/infrastructure/models.py` | `Station`, `GeocodeCache` |
| Gazetteer lookup | `backend/fuel/infrastructure/gazetteer.py` | `build_index`, `lookup` |

### HTTP

| What | File | Function |
|---|---|---|
| Route endpoint | `backend/fuel/interfaces/api/views.py` | `plan_route` |
| Health probe | `backend/fuel/interfaces/api/views.py` | `health` |
| Request validation | `backend/fuel/interfaces/api/serializers.py` | `RouteRequestSerializer`, `PlaceField` |
| Response building | `backend/fuel/interfaces/api/presenters.py` | `route_response` |
| URL map | `backend/fuel/interfaces/api/urls.py` | — |

### Data pipeline

| What | File | When it runs |
|---|---|---|
| Parse the raw CSV | `backend/fuel/management/commands/import_prices.py` | developer, once |
| Add coordinates | `backend/fuel/management/commands/geocode_stations.py` | developer, once |
| Load the committed dataset | `backend/fuel/management/commands/load_stations.py` | every deploy |

### Frontend

| What | File |
|---|---|
| App shell and request state | `frontend/src/App.jsx` |
| Search form | `frontend/src/components/RouteForm.jsx` |
| Leaflet map | `frontend/src/components/RouteMap.jsx` |
| Cost summary | `frontend/src/components/SummaryPanel.jsx` |
| Stop list | `frontend/src/components/StopList.jsx` |
| Fetch + formatting | `frontend/src/api.js` |

---

## The path of a request

```
POST /api/route/  {"start": "Dallas, TX", "finish": "Chicago, IL"}
  │
  ├─ views.plan_route                    validate the body
  ├─ RouteRequestSerializer              name | {lat,lon} | [lon,lat]
  │
  ├─ PlanRouteUseCase.execute
  │   ├─ _resolve × 2                    CachedGeocoder -> Nominatim -> DB
  │   ├─ CachedRouter.route              ◄── THE external call
  │   │
  │   ├─ _candidates
  │   │   ├─ corridor.cumulative_miles        2 ms
  │   │   ├─ corridor.resample               12 ms   33,997 -> 1,391 points
  │   │   └─ corridor.project_stations       97 ms   524 of 6,626 in corridor
  │   │
  │   └─ optimizer.plan_fuel_stops            2 ms   18 stops
  │
  └─ presenters.route_response           polyline or GeoJSON
```

Timings are from Los Angeles → New York, the longest route in the lower 48.

---

## Decisions worth defending

**No PostGIS.** 6,626 stations is about a megabyte. Two numpy arrays and a
grid index beat a spatial query and remove an install step. Measured: a
bounding-box prefilter takes 409 ms coast-to-coast because the box covers
the whole country; the grid takes 97 ms for identical results.

**The optimizer is optimal, not heuristic.** The gas station greedy — buy
just enough to reach anything cheaper in range, otherwise fill up — is
provably optimal for per-gallon purchases. It is checked against an
exhaustive dynamic program on hundreds of random routes in
`backend/fuel/tests/test_optimizer.py`.

**The destination is a station selling at $0.** It is therefore always
cheaper than wherever you are, so the rule buys exactly enough to coast in.
Termination needs no special case.

**Prices are averaged, not minimised.** 678 OPIS ids repeat with different
prices and no timestamps. Taking the minimum would let a station observed
six times get six chances at a low outlier, biasing the route toward
frequently sampled stations.

**The tank starts empty.** Starting with a free full tank makes any trip
under 500 miles cost exactly $0. With this model total gallons always
equals total miles ÷ MPG, which is what the question asks for.

**Caching is a decorator, not a branch.** `CachedRouter` wraps any
`RoutingPort`, so the strategy can change without touching provider code.

**Coordinates are city centroids.** Street-level geocoding returned one
match in forty, because the addresses are interchange descriptions. Hence a
corridor radius rather than a point test, and a `geocode_precision` column
so the limitation stays visible.
