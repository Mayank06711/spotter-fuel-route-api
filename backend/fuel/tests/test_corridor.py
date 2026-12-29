"""Corridor geometry tests."""

from __future__ import annotations

import numpy as np
from django.test import SimpleTestCase

from fuel.domain import corridor


def due_north(miles: float, vertices: int = 200) -> np.ndarray:
    """A straight line north from Dallas, roughly `miles` long."""
    span = miles / 69.0
    latitudes = np.linspace(32.0, 32.0 + span, vertices)
    return np.column_stack([latitudes, np.full(vertices, -97.0)])


class HaversineTests(SimpleTestCase):
    def test_known_distance(self) -> None:
        # Dallas to Chicago, great circle, is about 800 miles.
        miles = float(
            corridor.haversine_miles(
                np.array(32.7767), np.array(-96.7970),
                np.array(41.8781), np.array(-87.6298),
            )
        )
        self.assertAlmostEqual(miles, 800, delta=15)

    def test_zero_distance(self) -> None:
        value = float(
            corridor.haversine_miles(
                np.array(40.0), np.array(-100.0), np.array(40.0), np.array(-100.0)
            )
        )
        self.assertAlmostEqual(value, 0.0, places=6)


class CumulativeTests(SimpleTestCase):
    def test_matches_the_requested_length(self) -> None:
        route = due_north(500.0)
        cumulative = corridor.cumulative_miles(route)
        self.assertEqual(cumulative[0], 0.0)
        self.assertAlmostEqual(float(cumulative[-1]), 500.0, delta=5.0)

    def test_is_monotonic(self) -> None:
        cumulative = corridor.cumulative_miles(due_north(300.0))
        self.assertTrue(np.all(np.diff(cumulative) >= 0))


class ResampleTests(SimpleTestCase):
    def test_thins_the_route_but_keeps_the_ends(self) -> None:
        route = due_north(400.0, vertices=2000)
        cumulative = corridor.cumulative_miles(route)
        samples, sample_miles = corridor.resample(route, cumulative, step_miles=2.0)

        self.assertLess(len(samples), len(route))
        self.assertGreater(len(samples), 100)
        self.assertAlmostEqual(float(sample_miles[-1]), float(cumulative[-1]), places=6)


class ProjectStationsTests(SimpleTestCase):
    def setUp(self) -> None:
        self.route = due_north(400.0)
        self.cumulative = corridor.cumulative_miles(self.route)
        self.samples, self.sample_miles = corridor.resample(
            self.route, self.cumulative, 2.0
        )

    def test_finds_a_station_on_the_line_and_places_it(self) -> None:
        halfway = self.route[len(self.route) // 2]
        stations = np.array([[halfway[0], halfway[1]]])

        indices, miles, detours = corridor.project_stations(
            self.samples, self.sample_miles, stations, radius_miles=10.0
        )
        self.assertEqual(list(indices), [0])
        self.assertAlmostEqual(float(miles[0]), 200.0, delta=5.0)
        self.assertLess(float(detours[0]), 2.0)

    def test_excludes_a_station_outside_the_corridor(self) -> None:
        stations = np.array([[33.0, -94.0]])  # several hundred miles east
        indices, _, _ = corridor.project_stations(
            self.samples, self.sample_miles, stations, radius_miles=15.0
        )
        self.assertEqual(len(indices), 0)

    def test_results_come_back_ordered_along_the_route(self) -> None:
        picks = [self.route[index] for index in (150, 20, 90, 60)]
        stations = np.array([[point[0], point[1]] for point in picks])

        _, miles, _ = corridor.project_stations(
            self.samples, self.sample_miles, stations, radius_miles=10.0
        )
        self.assertEqual(list(miles), sorted(miles))

    def test_empty_inputs_are_handled(self) -> None:
        indices, _, _ = corridor.project_stations(
            self.samples, self.sample_miles, np.empty((0, 2)), radius_miles=10.0
        )
        self.assertEqual(len(indices), 0)
