"""
Turn a RoutePlan into the response body.

Two geometry formats are offered, mirroring what the mapping APIs
themselves do: Google's Routes API takes a polylineEncoding of
ENCODED_POLYLINE or GEO_JSON_LINESTRING, and a polylineQuality of
OVERVIEW or HIGH_QUALITY. The same two knobs appear here under the names
`geometry` and `quality`.

Encoded polyline is the default because it is several times smaller than
the equivalent GeoJSON for the same path.
"""

from __future__ import annotations

from fuel.domain import polyline
from fuel.domain.entities import Place, RoutePlan

POLYLINE_PRECISION = 6

# An overview geometry targets roughly this many vertices. Enough to draw a
# cross-country route without visible corner cutting, a fraction of the
# payload of the full 9,000 vertex original.
OVERVIEW_TARGET_VERTICES = 1200


def thin(coordinates: tuple[tuple[float, float], ...], target: int) -> list:
    """Keep every nth vertex, always keeping both endpoints."""
    if len(coordinates) <= target:
        return list(coordinates)
    stride = max(1, len(coordinates) // target)
    kept = list(coordinates[::stride])
    if kept[-1] != coordinates[-1]:
        kept.append(coordinates[-1])
    return kept


def place_payload(place: Place) -> dict:
    return {
        "query": place.query,
        "display_name": place.display_name,
        "latitude": round(place.point.latitude, 6),
        "longitude": round(place.point.longitude, 6),
    }


def geometry_payload(plan: RoutePlan, geometry_format: str, quality: str) -> dict:
    coordinates = plan.geometry.coordinates
    if quality != "high":
        coordinates = tuple(thin(coordinates, OVERVIEW_TARGET_VERTICES))

    if geometry_format == "geojson":
        return {
            "format": "geojson",
            "geometry": {
                "type": "LineString",
                # GeoJSON is longitude first.
                "coordinates": [[lon, lat] for lat, lon in coordinates],
            },
        }

    return {
        "format": f"polyline{POLYLINE_PRECISION}",
        "geometry": polyline.encode(list(coordinates), precision=POLYLINE_PRECISION),
        "precision": POLYLINE_PRECISION,
    }


def stop_payload(stop) -> dict:
    station = stop.station
    return {
        "opis_id": station.opis_id,
        "name": station.name,
        "address": station.address,
        "city": station.city,
        "state": station.state,
        "latitude": round(station.point.latitude, 6),
        "longitude": round(station.point.longitude, 6),
        "mile_marker": stop.mile_marker,
        "detour_miles": stop.detour_miles,
        "price_per_gallon": stop.price_per_gallon,
        "gallons": stop.gallons,
        "cost_usd": stop.cost_usd,
        "is_departure_fill": stop.is_departure_fill,
    }


def stops_geojson(plan: RoutePlan) -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [
                        stop.station.point.longitude,
                        stop.station.point.latitude,
                    ],
                },
                "properties": stop_payload(stop),
            }
            for stop in plan.stops
        ],
    }


def route_response(
    plan: RoutePlan,
    *,
    geometry_format: str,
    quality: str,
    range_miles: float,
    mpg: float,
    corridor_miles: float,
    provider: str,
    external_calls: int,
    route_cached: bool,
    elapsed_ms: float,
) -> dict:
    duration = plan.geometry.duration_seconds
    return {
        "start": place_payload(plan.start),
        "finish": place_payload(plan.finish),
        "route": {
            **geometry_payload(plan, geometry_format, quality),
            "total_miles": round(plan.total_miles, 2),
            "duration_hours": round(duration / 3600.0, 2) if duration else None,
        },
        "fuel": {
            "feasible": plan.feasible,
            "stop_count": len(plan.stops),
            "total_gallons": plan.total_gallons,
            "total_cost_usd": plan.total_cost_usd,
            "stops": [stop_payload(stop) for stop in plan.stops],
            "stops_geojson": stops_geojson(plan) if geometry_format == "geojson" else None,
            "notes": list(plan.notes),
        },
        "vehicle": {
            "range_miles": range_miles,
            "mpg": mpg,
            "corridor_miles": corridor_miles,
        },
        "assumptions": [
            "The tank starts empty and is filled at the cheapest station near the start.",
            "The vehicle arrives with an empty tank.",
            "Fuel may be bought by the gallon, not only in whole tanks.",
            "Station coordinates are city centroids, so stops are matched "
            "within a corridor rather than exactly on the road.",
            "Detour mileage to reach a station is reported but not added to "
            "fuel consumed.",
        ],
        "meta": {
            "routing_provider": provider,
            "external_api_calls": external_calls,
            "route_cached": route_cached,
            "elapsed_ms": round(elapsed_ms, 1),
        },
    }
