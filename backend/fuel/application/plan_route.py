"""
The use case: given two place names, produce a route and a fuel plan.

Everything this needs arrives through a port, so the whole thing can be
run against fakes. It owns the orchestration and nothing else -- no HTTP,
no ORM, no knowledge of which routing provider is in play.

The sequence is deliberately shaped around the external call budget: the
endpoints are resolved first (cached, often free), then exactly one
routing call, and from there every remaining step is local arithmetic.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np

from fuel.domain import corridor
from fuel.domain.entities import (
    CandidateStation,
    GeoPoint,
    Place,
    RouteGeometry,
    RoutePlan,
)
from fuel.domain.optimizer import plan_fuel_stops

logger = logging.getLogger(__name__)

# Route sampling step for station matching. Two miles is well under the
# corridor radius, so nothing within the corridor can slip between samples.
_SAMPLE_STEP_MILES = 2.0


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
    range_miles: float = 500.0
    mpg: float = 10.0
    corridor_miles: float = 15.0


@dataclass
class PlanOutcome:
    """The plan, plus what it cost to produce."""

    plan: RoutePlan
    external_calls: int = 0
    route_cached: bool = False
    candidates_considered: int = 0
    notes: list[str] = field(default_factory=list)


class PlanRouteUseCase:
    def __init__(self, router, geocoder, station_index=None) -> None:
        self._router = router
        self._geocoder = geocoder
        self._stations = station_index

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

        candidates = self._candidates(geometry, query.corridor_miles)
        fuel_plan = plan_fuel_stops(
            candidates,
            total_miles=geometry.total_miles,
            range_miles=query.range_miles,
            miles_per_gallon=query.mpg,
        )

        plan = RoutePlan(
            start=start,
            finish=finish,
            geometry=geometry,
            stops=fuel_plan.stops,
            total_miles=round(geometry.total_miles, 2),
            total_gallons=fuel_plan.total_gallons,
            total_cost_usd=fuel_plan.total_cost_usd,
            feasible=fuel_plan.feasible,
            notes=fuel_plan.notes,
        )

        return PlanOutcome(
            plan=plan,
            external_calls=calls,
            route_cached=route_cached,
            candidates_considered=len(candidates),
        )

    # ------------------------------------------------------------------
    def _candidates(
        self, geometry: RouteGeometry, corridor_miles: float
    ) -> list[CandidateStation]:
        """Project nearby stations onto the route.

        This is where the problem stops being geographic. Everything after
        it works on a line with prices along it.
        """
        if self._stations is None or len(self._stations) == 0:
            return []

        coordinates = np.asarray(geometry.coordinates, dtype=float)
        if coordinates.shape[0] < 2:
            return []

        cumulative = corridor.cumulative_miles(coordinates)
        samples, sample_miles = corridor.resample(
            coordinates, cumulative, _SAMPLE_STEP_MILES
        )

        indices, mile_markers, detours = corridor.project_stations(
            samples,
            sample_miles,
            self._stations.points,
            corridor_miles,
            cell_index=getattr(self._stations, "cell_index", None),
        )

        stations = self._stations.all_stations()
        return [
            CandidateStation(
                station=stations[int(index)],
                mile_marker=float(mile),
                detour_miles=float(detour),
            )
            for index, mile, detour in zip(indices, mile_markers, detours)
        ]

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
