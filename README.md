# Fuel Route API

A Django REST API that plans a driving route between two places in the USA
and works out where to buy fuel along it for the least money.

Vehicle model: **500 mile maximum range**, **10 miles per gallon**.

---

## How it works

The hard part of this problem is not the routing, it is that the supplied
price list has no coordinates — only strings like `I-44, EXIT 283 & US-69`.
Matching 8,151 of those to a route at request time would be both slow and a
heavy external dependency, so the work is split in two:

**Offline, once.** Every station is geocoded and the result is committed to
the repository as `backend/data/stations.csv`.

**Online, per request.** One routing call, then everything else is local
arithmetic over an in-memory array.

```
request -> cache? -> geocode endpoints (cached) -> ONE routing call
        -> decode polyline -> project stations onto route
        -> optimise fuel stops -> respond
```

---

## Running it

### Local

```bash
py -3.12 -m venv .venv
.venv/Scripts/activate        # Windows
# source .venv/bin/activate   # macOS / Linux

pip install -r backend/requirements.txt
cd backend
cp .env.example .env
python manage.py migrate
python manage.py load_stations
python manage.py runserver
```

```bash
curl http://127.0.0.1:8000/api/health/
```

### Docker

```bash
docker compose up --build
```

---

## Management commands

| Command | When | What it does |
|---|---|---|
| `load_stations` | every deploy | Loads the committed geocoded dataset. No network. |
| `import_prices` | developer only | Parses the raw assessment CSV into stations. |
| `geocode_stations` | developer only | Adds coordinates. Needs network. Writes `data/stations.csv`. |

---

## Data notes

The supplied CSV is not a clean list of stations:

- **8,151 rows, 6,738 distinct OPIS ids.** Stations recur with several prices
  and no timestamps. Repeated rows are **averaged**, not minimised — taking the
  minimum biases the optimizer toward stations that simply happen to have been
  observed more often.
- **620 rows are Canadian** (ON, AB, BC, MB, SK, YT, QC, NS, NB). The assignment
  restricts routing to the USA, so they are excluded. 6,626 stations remain.
- **No coordinates.** See below.

### Geocoding

Street-level geocoding does not work on this data. The address column holds
interchange descriptions, and a probe of 40 addresses against the US Census
batch geocoder returned **one** match.

City and state, however, are present on every row:

| Source | Stations | Precision |
|---|---|---|
| Census Gazetteer place centroid | 6,318 (95.4%) | city |
| Nominatim | 308 (4.6%) | city |
| **Total** | **6,626 (100%)** | |

Because these are centroids rather than rooftops, stations are matched to a
route with a **corridor radius** rather than a point test, and every station
records which source placed it.

---

## Licence

MIT. See [LICENSE](LICENSE).
