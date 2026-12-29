"""Use case tests. No network, no database -- that is the point of the ports."""

from __future__ import annotations

from django.test import SimpleTestCase

from fuel.application.plan_route import (
    PlanRouteUseCase,
    RoutePlanningError,
    RouteQuery,
)
from fuel.domain.entities import GeoPoint
from fuel.tests.fakes import FakeGeocoder, FakeRouter, straight_route

DALLAS = GeoPoint(32.7767, -96.7970)
CHICAGO = GeoPoint(41.8781, -87.6298)


class PlanRouteUseCaseTests(SimpleTestCase):
    def setUp(self) -> None:
        self.geocoder = FakeGeocoder({"Dallas, TX": DALLAS, "Chicago, IL": CHICAGO})
        self.router = FakeRouter(straight_route(900.0))
        self.use_case = PlanRouteUseCase(router=self.router, geocoder=self.geocoder)

    def test_resolves_names_and_routes(self) -> None:
        outcome = self.use_case.execute(
            RouteQuery(start_text="Dallas, TX", finish_text="Chicago, IL")
        )
        self.assertEqual(outcome.plan.total_miles, 900.0)
        self.assertEqual(self.router.calls, 1)
        self.assertEqual(outcome.external_calls, 3)  # two geocodes plus one route

    def test_coordinates_skip_geocoding_entirely(self) -> None:
        outcome = self.use_case.execute(
            RouteQuery(start_point=DALLAS, finish_point=CHICAGO)
        )
        self.assertEqual(self.geocoder.network_calls, 0)
        self.assertEqual(outcome.external_calls, 1)

    def test_missing_start_is_rejected(self) -> None:
        with self.assertRaises(RoutePlanningError) as caught:
            self.use_case.execute(RouteQuery(finish_text="Chicago, IL"))
        self.assertEqual(caught.exception.field_name, "start")

    def test_unknown_place_is_reported_against_its_field(self) -> None:
        with self.assertRaises(RoutePlanningError) as caught:
            self.use_case.execute(
                RouteQuery(start_text="Atlantis", finish_text="Chicago, IL")
            )
        self.assertEqual(caught.exception.field_name, "start")

    def test_no_route_found_is_reported(self) -> None:
        use_case = PlanRouteUseCase(router=FakeRouter(None), geocoder=self.geocoder)
        with self.assertRaises(RoutePlanningError):
            use_case.execute(
                RouteQuery(start_text="Dallas, TX", finish_text="Chicago, IL")
            )
