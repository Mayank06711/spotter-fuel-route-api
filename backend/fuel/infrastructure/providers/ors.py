"""
OpenRouteService routing client.

The fallback for when the public OSRM demo server is unavailable or rate
limited. It needs a free API key, so it stays opt-in: set ORS_API_KEY and
ROUTING_PROVIDER=ors.

Kept behind the same RoutingPort as OSRM, so swapping providers changes
one environment variable and nothing else.
"""

from __future__ import annotations

import logging

import requests
from django.conf import settings

from fuel.domain import polyline
from fuel.domain.entities import GeoPoint, RouteGeometry

logger = logging.getLogger(__name__)

METERS_PER_MILE = 1609.344
ORS_ENDPOINT = "https://api.openrouteservice.org/v2/directions/{profile}"


class ORSRouter:
    name = "ors"

    def __init__(
        self,
        api_key: str | None = None,
        profile: str = "driving-hgv",
        timeout: float | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.ORS_API_KEY
        # driving-hgv is the heavy goods vehicle profile, which is a closer
        # match for a 500 mile range truck than the car profile.
        self.profile = profile
        self.timeout = timeout or settings.EXTERNAL_HTTP_TIMEOUT

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def route(self, start: GeoPoint, finish: GeoPoint) -> RouteGeometry | None:
        if not self.available:
            logger.warning("ORS selected but ORS_API_KEY is empty")
            return None

        try:
            response = requests.post(
                ORS_ENDPOINT.format(profile=self.profile),
                json={
                    "coordinates": [
                        [start.longitude, start.latitude],
                        [finish.longitude, finish.latitude],
                    ],
                    "instructions": False,
                },
                headers={
                    "Authorization": self.api_key,
                    "Content-Type": "application/json",
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            logger.warning("ORS request failed: %s", exc)
            return None

        routes = payload.get("routes") or []
        if not routes:
            return None

        best = routes[0]
        # ORS encodes at precision 5, unlike the polyline6 asked of OSRM.
        coordinates = polyline.decode(best.get("geometry", ""), precision=5)
        if len(coordinates) < 2:
            return None

        summary = best.get("summary", {})
        return RouteGeometry(
            coordinates=tuple(coordinates),
            total_miles=float(summary.get("distance", 0.0)) / METERS_PER_MILE,
            duration_seconds=float(summary.get("duration", 0.0)) or None,
        )
