"""
Nominatim geocoding client.

Used in two places:
  - resolving the caller's start/finish strings at request time
  - filling in the few hundred stations the Gazetteer cannot place

Nominatim's usage policy asks for an identifying User-Agent and at most
one request per second, both of which are honoured here. Results are
cached in the database, so a repeated place name costs no call at all.
"""

from __future__ import annotations

import logging
import threading
import time

import requests
from django.conf import settings

from fuel.domain.entities import GeoPoint, Place

logger = logging.getLogger(__name__)

_MIN_INTERVAL_SECONDS = 1.0
_rate_lock = threading.Lock()
_last_call_at = 0.0


def _throttle() -> None:
    """Serialise calls to at most one per second, process-wide."""
    global _last_call_at
    with _rate_lock:
        elapsed = time.monotonic() - _last_call_at
        if elapsed < _MIN_INTERVAL_SECONDS:
            time.sleep(_MIN_INTERVAL_SECONDS - elapsed)
        _last_call_at = time.monotonic()


class NominatimGeocoder:
    """Free-text place name -> coordinates, restricted to the USA."""

    def __init__(
        self,
        base_url: str | None = None,
        user_agent: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self.base_url = (base_url or settings.NOMINATIM_BASE_URL).rstrip("/")
        self.user_agent = user_agent or settings.GEOCODER_USER_AGENT
        self.timeout = timeout or settings.EXTERNAL_HTTP_TIMEOUT
        # Counts requests that actually left the process. A database cache
        # hit is not an external call, and the response reports this number.
        self.network_calls = 0

    def geocode(self, query: str) -> Place | None:
        text = (query or "").strip()
        if not text:
            return None

        cached = self._from_cache(text)
        if cached is not None:
            return cached

        _throttle()
        self.network_calls += 1
        try:
            response = requests.get(
                f"{self.base_url}/search",
                params={
                    "q": text,
                    "format": "jsonv2",
                    "limit": 1,
                    "countrycodes": "us",
                    "addressdetails": 0,
                },
                headers={"User-Agent": self.user_agent},
                timeout=self.timeout,
            )
            response.raise_for_status()
            results = response.json()
        except (requests.RequestException, ValueError) as exc:
            logger.warning("Nominatim lookup failed for %r: %s", text, exc)
            return None

        if not results:
            return None

        first = results[0]
        try:
            place = Place(
                query=text,
                point=GeoPoint(float(first["lat"]), float(first["lon"])),
                display_name=first.get("display_name", ""),
            )
        except (KeyError, TypeError, ValueError):
            return None

        self._to_cache(place)
        return place

    # ------------------------------------------------------------------
    @staticmethod
    def _normalise(query: str) -> str:
        return " ".join(query.lower().split())

    def _from_cache(self, query: str) -> Place | None:
        from fuel.infrastructure.models import GeocodeCache

        key = self._normalise(query)
        entry = GeocodeCache.objects.filter(query=key).first()
        if entry is None:
            return None
        GeocodeCache.objects.filter(pk=entry.pk).update(hit_count=entry.hit_count + 1)
        return Place(
            query=query,
            point=GeoPoint(entry.latitude, entry.longitude),
            display_name=entry.display_name,
        )

    def _to_cache(self, place: Place) -> None:
        from fuel.infrastructure.models import GeocodeCache

        GeocodeCache.objects.update_or_create(
            query=self._normalise(place.query),
            defaults={
                "latitude": place.point.latitude,
                "longitude": place.point.longitude,
                "display_name": place.display_name[:512],
                "provider": "nominatim",
            },
        )
