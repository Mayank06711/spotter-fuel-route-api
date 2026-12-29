"""
OSRM routing client.

Chosen as the default because it needs no API key: anyone can clone this
repository and get a working route without signing up for anything.

One request returns the full geometry and the total distance, which is
the entire routing budget for a request.
"""

from __future__ import annotations

import logging

import requests
from django.conf import settings

from fuel.domain import polyline
from fuel.domain.entities import GeoPoint, RouteGeometry

logger = logging.getLogger(__name__)

METERS_PER_MILE = 1609.344

# polyline6 keeps roughly 0.1 m resolution. Cheap, and it stops long routes
# from visibly corner-cutting when drawn on a map.
_GEOMETRY_PRECISION = 6


class OSRMRouter:
    """Driving directions from an OSRM instance."""

    name = "osrm"

    def __init__(self, base_url: str | None = None, timeout: float | None = None) -> None:
        self.base_url = (base_url or settings.OSRM_BASE_URL).rstrip("/")
        self.timeout = timeout or settings.EXTERNAL_HTTP_TIMEOUT

    def route(self, start: GeoPoint, finish: GeoPoint) -> RouteGeometry | None:
        # OSRM takes longitude first.
        coordinates = (
            f"{start.longitude},{start.latitude};"
            f"{finish.longitude},{finish.latitude}"
        )
        url = f"{self.base_url}/route/v1/driving/{coordinates}"

        try:
            response = requests.get(
                url,
                params={
                    "overview": "full",
                    "geometries": f"polyline{_GEOMETRY_PRECISION}",
                    "alternatives": "false",
                    "steps": "false",
                },
                timeout=self.timeout,
                headers={"User-Agent": settings.GEOCODER_USER_AGENT},
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            logger.warning("OSRM request failed: %s", exc)
            return None

        if payload.get("code") != "Ok" or not payload.get("routes"):
            logger.info("OSRM returned no route: %s", payload.get("code"))
            return None

        best = payload["routes"][0]
        coordinates_decoded = polyline.decode(
            best.get("geometry", ""), precision=_GEOMETRY_PRECISION
        )
        if len(coordinates_decoded) < 2:
            return None

        return RouteGeometry(
            coordinates=tuple(coordinates_decoded),
            total_miles=float(best.get("distance", 0.0)) / METERS_PER_MILE,
            duration_seconds=float(best.get("duration", 0.0)) or None,
        )
