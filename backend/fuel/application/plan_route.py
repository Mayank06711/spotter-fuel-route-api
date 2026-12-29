"""
The use case: given two place names, produce a route and a fuel plan.

Everything this needs arrives through a port, so the whole thing can be
run against fakes. It owns the orchestration and nothing else -- no HTTP,
no ORM, no knowledge of which routing provider is in play.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from fuel.domain.entities import GeoPoint, Place, RoutePlan

logger = logging.getLogger(__name__)


class RoutePlanningError(Exception):
    """Raised when a route cannot be produced. Carries a user-safe message."""

    def __init__(self, message: str, *, field_name: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.field_name = field_name


@dataclass(frozen=True, slots=True)
class RouteQuery:
    """What was asked for.

    Either a text description or an explicit point. Supplying points skips
    geocoding entirely, which takes the request down to a single external
    call.
    """

    start_text: str = ""
    finish_text: str = ""
    start_point: GeoPoint | None = None
    finish_point: GeoPoint | None = None


@dataclass
class PlanOutcome:
    """The plan, plus what it cost to produce."""

    plan: RoutePlan
    external_calls: int = 0
    route_cached: bool = False
    notes: list[str] = field(default_factory=list)


class PlanRouteUseCase:
    def __init__(self, router, geocoder) -> None:
        self._router = router
        self._geocoder = geocoder

    def execute(self, query: RouteQuery) -> PlanOutcome:
        calls = 0

        start, geocoded = self._resolve(query.start_point, query.start_text, "start")
        calls += geocoded
        finish, geocoded = self._resolve(query.finish_point, query.finish_text, "finish")
        calls += geocoded

        geometry = self._router.route(start.point, finish.point)
        route_cached = getattr(self._router, "last_call_was_cached", False)
        if not route_cached:
            calls += 1

        if geometry is None:
            raise RoutePlanningError(
                "No drivable route was found between those two places."
            )

        plan = RoutePlan(
            start=start,
            finish=finish,
            geometry=geometry,
            stops=(),
            total_miles=round(geometry.total_miles, 2),
            total_gallons=0.0,
            total_cost_usd=0.0,
            feasible=True,
            notes=(),
        )

        return PlanOutcome(plan=plan, external_calls=calls, route_cached=route_cached)

    # ------------------------------------------------------------------
    def _resolve(
        self, point: GeoPoint | None, text: str, label: str
    ) -> tuple[Place, int]:
        """Return the resolved place and how many external calls it cost."""
        if point is not None:
            return Place(query=text or f"{point.latitude},{point.longitude}",
                         point=point, display_name=text), 0

        if not text.strip():
            raise RoutePlanningError(
                f"A {label} location is required.", field_name=label
            )

        before = getattr(self._geocoder, "calls_made", 0)
        place = self._geocoder.geocode(text)
        after = getattr(self._geocoder, "calls_made", 0)

        if place is None:
            raise RoutePlanningError(
                f"Could not find '{text}' in the USA.", field_name=label
            )
        return place, max(after - before, 0)
