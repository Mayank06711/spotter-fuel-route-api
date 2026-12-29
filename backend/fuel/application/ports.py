"""
Ports: what the application layer needs from the outside world.

These are typing.Protocol definitions, so nothing has to inherit from
them. An implementation qualifies by having the right shape, which keeps
the dependency arrow pointing inward: infrastructure knows about the
application layer, never the reverse.

The practical payoff is that the use case can be exercised against a
handful of fakes, with no HTTP and no database.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from fuel.domain.entities import GeoPoint, Place, RouteGeometry, Station


@runtime_checkable
class GeocodingPort(Protocol):
    """Turn a free-text place name into coordinates."""

    def geocode(self, query: str) -> Place | None: ...


@runtime_checkable
class RoutingPort(Protocol):
    """Turn two points into a driveable route."""

    name: str

    def route(self, start: GeoPoint, finish: GeoPoint) -> RouteGeometry | None: ...


@runtime_checkable
class StationRepositoryPort(Protocol):
    """Supply every station the optimizer may consider."""

    def all_stations(self) -> list[Station]: ...
