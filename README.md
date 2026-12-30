# Fuel Route API

A Django REST API that plans a driving route between two places in the USA
and works out where to buy fuel along it for the least money.

Vehicle model: **500 mile range**, **10 miles per gallon** — both configurable.

```bash
docker compose up --build        # http://localhost:3000
```

---

## What it returns

```bash
curl -X POST http://localhost:8000/api/route/ \
  -H 'Content-Type: application/json' \
  -d '{"start": "Dallas, TX", "finish": "Chicago, IL"}'
```

```jsonc
{
  "start":  { "query": "Dallas, TX",  "latitude": 32.776, "longitude": -96.797 },
  "finish": { "query": "Chicago, IL", "latitude": 41.876, "longitude": -87.624 },

  "route": {
    "format": "polyline6",
    "geometry": "qnd~Ej~{lS...",
    "total_miles": 968.66,
    "duration_hours": 17.18
  },

  "fuel": {
    "feasible": true,
    "stop_count": 5,
    "total_gallons": 96.87,
    "total_cost_usd": 274.31,
    "stops": [
      {
        "opis_id": 12345,
        "name": "One9 #1248",
        "city": "Wilmer", "state": "TX",
        "latitude": 32.59, "longitude": -96.68,
        "mile_marker": 0.0,
        "detour_miles": 13.5,
        "price_per_gallon": 2.756,
        "gallons": 50.0,
        "cost_usd": 137.78,
        "is_departure_fill": true
      }
    ],
    "notes": []
  },

  "vehicle": { "range_miles": 500, "mpg": 10, "corridor_miles": 15 },
  "assumptions": [ "..." ],
  "meta": {
    "routing_provider": "osrm",
    "external_api_calls": 1,
    "route_cached": false,
    "elapsed_ms": 1189.9
  }
}
```

The response carries its own `assumptions` and `notes`, so the fuel model is
visible in the output rather than buried in this file.

---

## The external call budget

The brief asks for one routing call, with two or three acceptable.

| Scenario | Calls |
|---|---|
| Coordinates supplied instead of names | **1** |
| Place names already geocoded | **1** |
| Fully cold | **3** (2 geocode + 1 route) |
| Route requested before | **0** — served in ~4 ms |

Geocodes are cached in the database and in memory; routes are cached on
rounded coordinates, so two requests a metre apart share one call.

In production the cache backend is the **database**, not locmem. Under
gunicorn, locmem gives each worker its own cache, so a repeated route lands
on a cold worker two times in three and pays for a call it should not need.
That only shows up once it runs behind more than one process.

---

## Request options

| Field | Default | Notes |
|---|---|---|
| `start`, `finish` | required | `"Dallas, TX"`, `{"latitude":…,"longitude":…}` or `[lon, lat]` |
| `geometry` | `polyline` | or `geojson` |
| `quality` | `overview` | or `high` for every vertex |
| `range_miles` | 500 | |
| `mpg` | 10 | |
| `corridor_miles` | 15 | how far off-route a station may be |

`GET /api/route/?start=Dallas,+TX&finish=Chicago,+IL` works too, for quick checks.

The two geometry knobs mirror Google's Routes API on purpose — their
`polylineEncoding` (`ENCODED_POLYLINE` / `GEO_JSON_LINESTRING`) and
`polylineQuality` (`OVERVIEW` / `HIGH_QUALITY`).

---

## How it works

Matching 8,151 prices to a route needs coordinates, and the CSV has none —
only strings like `I-44, EXIT 283 & US-69`. So the work splits:

**Offline, once** — every station is geocoded, and the result is committed
as `backend/data/stations.csv`.

**Per request** — one routing call, then local arithmetic:

```
geocode endpoints (cached)
  -> ONE routing call
  -> decode polyline, measure distance along it
  -> project nearby stations onto the route   <- becomes 1-dimensional here
  -> solve the gas station problem
```

Measured on Los Angeles → New York (2,794 mi, 33,997 vertices):

| Step | Time |
|---|---|
| Cumulative distance | 2 ms |
| Resample to 1,391 points | 12 ms |
| Match 524 of 6,626 stations | 97 ms |
| Optimise (18 stops) | 2 ms |
| **Local total** | **~113 ms** |

### The optimizer

Classic gas station problem. At each station, look ahead one tank:

- Something cheaper in range → buy only enough to reach the nearest one.
- Nothing cheaper in range → fill up, then drive to the cheapest reachable.

This is **optimal**, not a heuristic, when fuel is sold by the gallon. The
destination is modelled as a station selling at $0, so it is always cheaper
than wherever you are and termination needs no special case.

It is verified against an exhaustive dynamic program on hundreds of random
routes, because a subtly wrong greedy still returns plausible numbers.

### No PostGIS

6,626 stations is about a megabyte. Two numpy arrays plus a coarse grid
index beat a spatial query and remove an install step.

A bounding-box prefilter is the obvious approach and it collapses on long
routes — coast to coast, the box covers the country. Measured: **409 ms with
a bounding box, 97 ms with the grid**, identical results.

---

## Assumptions

The brief leaves these open, so they are stated rather than guessed at
silently:

- **The tank starts empty and is filled at the origin.** Starting with a
  free full tank would make any trip under 500 miles cost exactly $0. With
  this model, total gallons always equals total miles ÷ MPG.
- **The vehicle arrives empty.**
- **Fuel is sold by the gallon**, not in whole tanks.
- **Detour mileage is reported but not charged**, since a station's
  coordinates are a city centroid rather than its forecourt.
- **No truck stop near the origin?** The dataset is truck stops, which sit
  on interstates — there is none within 60 miles of downtown Los Angeles.
  The departure fill is then priced from the first station on the route,
  flagged `is_departure_fill`, with a note saying where the price came from.

---

## The data

The supplied CSV is not a clean list of stations.

| | |
|---|---|
| Rows | 8,151 |
| Distinct OPIS ids | 6,738 (678 repeat, up to 6×) |
| Canadian rows | 620 — excluded, the brief says USA |
| **Stations used** | **6,626** |
| Price range | $2.687 – $6.399 |

**Repeated rows are averaged, not minimised.** A station seen six times
would otherwise get six chances at a low outlier, making frequently
sampled stations look cheaper than they are and pulling the route toward
them. `price_min` and `price_max` are kept so the spread stays inspectable.

### Geocoding

Street-level geocoding does not work here. The address column holds
interchange descriptions, and a probe of 40 addresses against the US Census
batch geocoder returned **one** match. City and state, however, are present
on every row:

| Source | Stations | Precision |
|---|---|---|
| Census Gazetteer centroid | 6,318 (95.4%) | city |
| Nominatim | 308 (4.6%) | city |
| **Total** | **6,626 (100%)** | |

Because these are centroids, stations are matched within a **corridor
radius** rather than by a point test, and each row records which source
placed it.

---

## Running it

### Docker

```bash
docker compose up --build
```

`web` on :3000 serves the SPA and proxies `/api/` to `api` by service name
over the compose network — so the browser sees one origin and **no CORS is
involved at all**. `api` on :8000 is also exposed for direct calls.

Both images are multi-stage: the backend compiles wheels in stage 1 and
installs them into a clean slim image, so no compiler ships; the frontend
builds with Node and ships only `dist/` on nginx, so `node_modules` never
reaches the image.

### Local

```bash
py -3.12 -m venv .venv && .venv/Scripts/activate
pip install -r backend/requirements.txt
cd backend && cp .env.example .env
python manage.py migrate && python manage.py load_stations
python manage.py runserver
```

```bash
cd frontend && npm install && npm run dev      # :5173, proxies to :8000
```

### Tests

```bash
cd backend && python manage.py test fuel.tests
```

25 tests. None touch the network or the database — that is what the ports
are for.

---

## Stack

| | | |
|---|---|---|
| Python 3.12 | Django 6.1.4 | DRF 3.18.3 |
| numpy | OSRM (keyless) | Nominatim |
| React 19 | Vite 6 | react-leaflet 5 |

Django 6.1.4 is the latest stable release and requires Python ≥ 3.12.
Versions were pinned by installing into a clean venv, not guessed.

Routing sits behind a `typing.Protocol` port, so OSRM (default, no key) and
OpenRouteService (`ROUTING_PROVIDER=ors` + `ORS_API_KEY`, hgv profile) are
interchangeable through one environment variable.

---

## Layout

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full code map — every concept
mapped to its file and function.

```
backend/fuel/
  domain/           pure Python: optimizer, corridor, polyline, entities
  application/      use case and ports
  infrastructure/   ORM, HTTP clients, caches, station index
  interfaces/api/   serializers, views, presenters
frontend/src/       React + react-leaflet
```

`domain/` imports nothing from Django. That is what makes the optimizer
testable without a database.

---

## Licence

MIT. See [LICENSE](LICENSE).
