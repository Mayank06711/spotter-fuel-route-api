"""
Test doubles for the ports.

These exist to make a point: because the application layer depends on
protocols rather than on requests or the ORM, the whole use case runs
with no network and no database.
"""

from __future__ import annotations

from fuel.domain.entities import GeoPoint, Place, RouteGeometry


class FakeGeocoder:
    def __init__(self, answers: dict[str, GeoPoint] | None = None) -> None:
        self.answers = answers or {}
        self.network_calls = 0
        self.calls_made = 0

    def geocode(self, query: str) -> Place | None:
        self.network_calls += 1
        self.calls_made += 1
        point = self.answers.get(query)
        if point is None:
            return None
        return Place(query=query, point=point, display_name=query)


class FakeRouter:
    name = "fake"

    def __init__(self, geometry: RouteGeometry | None = None) -> None:
        self.geometry = geometry
        self.calls = 0
        self.last_call_was_cached = False

    def route(self, start: GeoPoint, finish: GeoPoint) -> RouteGeometry | None:
        self.calls += 1
        return self.geometry


def straight_route(miles: float = 600.0, vertices: int = 50) -> RouteGeometry:
    """A due-north line of a known length, for geometry-independent tests."""
    # One degree of latitude is about 69 miles.
    span = miles / 69.0
    coordinates = tuple(
        (32.0 + span * index / (vertices - 1), -97.0) for index in range(vertices)
    )
    return RouteGeometry(
        coordinates=coordinates, total_miles=miles, duration_seconds=miles * 60
    )
