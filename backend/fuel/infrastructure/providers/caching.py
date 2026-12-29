"""
Caching wrappers around the external providers.

Written as decorators rather than as branches inside the clients, so the
caching strategy can change without touching provider code and the use
case stays unaware that any of it happens.

This is what moves the external call count from three to one on a warm
path, and to zero for a route that has been asked for before.
"""

from __future__ import annotations

import hashlib
import logging

from django.core.cache import cache

from fuel.domain.entities import GeoPoint, Place, RouteGeometry

logger = logging.getLogger(__name__)

ROUTE_CACHE_SECONDS = 60 * 60 * 24 * 7
GEOCODE_CACHE_SECONDS = 60 * 60 * 24 * 30

# Coordinates are rounded before they become a cache key. Two requests that
# differ in the fifth decimal place -- about a metre -- describe the same
# drive, and should not each cost a routing call.
_KEY_PRECISION = 4


def _route_key(start: GeoPoint, finish: GeoPoint, provider: str) -> str:
    raw = (
        f"{provider}:"
        f"{round(start.latitude, _KEY_PRECISION)},"
        f"{round(start.longitude, _KEY_PRECISION)}:"
        f"{round(finish.latitude, _KEY_PRECISION)},"
        f"{round(finish.longitude, _KEY_PRECISION)}"
    )
    return "route:" + hashlib.sha256(raw.encode()).hexdigest()[:32]


class CachedRouter:
    """Wraps a RoutingPort and remembers its answers."""

    def __init__(self, router) -> None:
        self._router = router
        self.name = getattr(router, "name", "unknown")
        self.last_call_was_cached = False

    def route(self, start: GeoPoint, finish: GeoPoint) -> RouteGeometry | None:
        key = _route_key(start, finish, self.name)

        cached = cache.get(key)
        if cached is not None:
            self.last_call_was_cached = True
            return cached

        self.last_call_was_cached = False
        geometry = self._router.route(start, finish)
        if geometry is not None:
            cache.set(key, geometry, ROUTE_CACHE_SECONDS)
        return geometry


class CachedGeocoder:
    """Wraps a GeocodingPort with an in-process cache.

    The underlying Nominatim client already persists results to the
    database; this spares even that query on a hot path.
    """

    def __init__(self, geocoder) -> None:
        self._geocoder = geocoder

    @property
    def calls_made(self) -> int:
        """Network calls made by the wrapped geocoder, not lookups served."""
        return getattr(self._geocoder, "network_calls", 0)

    def geocode(self, query: str) -> Place | None:
        key = "geocode:" + hashlib.sha256(
            " ".join(query.lower().split()).encode()
        ).hexdigest()[:32]

        cached = cache.get(key)
        if cached is not None:
            return cached

        place = self._geocoder.geocode(query)
        if place is not None:
            cache.set(key, place, GEOCODE_CACHE_SECONDS)
        return place
