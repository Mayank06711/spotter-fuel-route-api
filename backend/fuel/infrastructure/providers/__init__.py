"""Provider selection.

The use case asks for a RoutingPort and gets whichever implementation the
configuration names. Nothing above this module knows which one it is.
"""

from __future__ import annotations

from django.conf import settings

from fuel.infrastructure.providers.nominatim import NominatimGeocoder
from fuel.infrastructure.providers.ors import ORSRouter
from fuel.infrastructure.providers.osrm import OSRMRouter

__all__ = ["NominatimGeocoder", "ORSRouter", "OSRMRouter", "get_router", "get_geocoder"]


def get_router():
    """The configured routing provider.

    ORS is used when explicitly selected and a key is present; otherwise
    OSRM, which needs no key at all.
    """
    if settings.ROUTING_PROVIDER.lower() == "ors":
        router = ORSRouter()
        if router.available:
            return router
    return OSRMRouter()


def get_geocoder():
    return NominatimGeocoder()
