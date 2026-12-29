"""
Domain entities.

Pure Python: no Django, no requests, no database. Everything here can be
constructed and tested in isolation, which is what makes the optimizer
unit-testable without a migration or a network call.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class GeoPoint:
    latitude: float
    longitude: float

    def as_lonlat(self) -> tuple[float, float]:
        """Most routing APIs take longitude first. Be explicit about it."""
        return (self.longitude, self.latitude)


@dataclass(frozen=True, slots=True)
class Place:
    """A resolved endpoint: what the caller asked for, and where it is."""

    query: str
    point: GeoPoint
    display_name: str = ""


@dataclass(frozen=True, slots=True)
class Station:
    """A fuel station, as the optimizer sees it."""

    opis_id: int
    name: str
    address: str
    city: str
    state: str
    price_per_gallon: float
    point: GeoPoint


@dataclass(frozen=True, slots=True)
class CandidateStation:
    """A station projected onto the route.

    mile_marker is how far along the route the station sits. That single
    number is what turns a geographic problem into a one-dimensional one.
    """

    station: Station
    mile_marker: float
    detour_miles: float


@dataclass(frozen=True, slots=True)
class FuelStop:
    """A decision: buy this many gallons here."""

    station: Station
    mile_marker: float
    detour_miles: float
    gallons: float
    price_per_gallon: float
    cost_usd: float
    # True for the tank bought before setting off. The vehicle really is at
    # mile zero, but the price comes from a nearby station, which on some
    # routes is not nearby at all -- see the optimizer's origin handling.
    is_departure_fill: bool = False


@dataclass(frozen=True, slots=True)
class RouteGeometry:
    """The driven path. Coordinates are (latitude, longitude) pairs."""

    coordinates: tuple[tuple[float, float], ...]
    total_miles: float
    duration_seconds: float | None = None


@dataclass(frozen=True, slots=True)
class RoutePlan:
    """The complete answer to one request."""

    start: Place
    finish: Place
    geometry: RouteGeometry
    stops: tuple[FuelStop, ...]
    total_miles: float
    total_gallons: float
    total_cost_usd: float
    feasible: bool = True
    notes: tuple[str, ...] = ()
