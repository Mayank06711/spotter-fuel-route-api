"""
Tests for the fuel stop optimizer.

The important one is test_matches_brute_force_on_random_routes. A greedy
rule that looks right and is subtly wrong still produces plausible
numbers, so the greedy is checked against an exhaustive dynamic program
on hundreds of random instances rather than against hand-picked answers.
"""

from __future__ import annotations

import math
import random
from functools import lru_cache

from django.test import SimpleTestCase

from fuel.domain.entities import CandidateStation, GeoPoint, Station
from fuel.domain.optimizer import plan_fuel_stops

MPG = 10.0


def make_candidate(mile: float, price: float, opis_id: int = 0) -> CandidateStation:
    return CandidateStation(
        station=Station(
            opis_id=opis_id or int(mile),
            name=f"Station @{mile:g}",
            address="",
            city="Somewhere",
            state="TX",
            price_per_gallon=price,
            point=GeoPoint(32.0, -97.0),
        ),
        mile_marker=mile,
        detour_miles=0.0,
    )


def brute_force_min_cost(
    positions: list[int], prices: list[float], total_miles: int, range_miles: int
) -> float:
    """Exhaustive search over integer fuel levels.

    Purchases in the optimal fractional solution are always differences of
    station positions, so with integer positions an integer-stepped search
    finds the true optimum.
    """
    destination = len(positions)
    all_positions = [*positions, total_miles]
    all_prices = [*prices, 0.0]

    @lru_cache(maxsize=None)
    def best(node: int, fuel: int) -> float:
        if node == destination:
            return 0.0
        result = math.inf
        for buy in range(0, range_miles - fuel + 1):
            level = fuel + buy
            spend = (buy / MPG) * all_prices[node]
            if spend >= result:
                break
            for nxt in range(node + 1, destination + 1):
                distance = all_positions[nxt] - all_positions[node]
                if distance > level:
                    break
                onward = best(nxt, level - distance)
                if onward < math.inf:
                    result = min(result, spend + onward)
        return result

    answer = best(0, 0)
    best.cache_clear()
    return answer


class OptimizerTests(SimpleTestCase):
    def test_single_station_buys_exactly_the_trip(self) -> None:
        plan = plan_fuel_stops([make_candidate(0, 3.00)], 200.0, 500.0, MPG)
        self.assertTrue(plan.feasible)
        self.assertEqual(len(plan.stops), 1)
        self.assertAlmostEqual(plan.total_gallons, 20.0, places=3)
        self.assertAlmostEqual(plan.total_cost_usd, 60.0, places=2)

    def test_total_gallons_always_matches_distance(self) -> None:
        candidates = [make_candidate(mile, 3.0 + (mile % 7) / 10) for mile in range(0, 1200, 60)]
        plan = plan_fuel_stops(candidates, 1200.0, 500.0, MPG)
        self.assertTrue(plan.feasible)
        self.assertAlmostEqual(plan.total_gallons, 120.0, places=1)

    def test_defers_purchase_to_a_cheaper_station_in_range(self) -> None:
        # Expensive at the start, cheap 100 miles on: buy only enough to reach it.
        candidates = [make_candidate(0, 5.00), make_candidate(100, 2.00)]
        plan = plan_fuel_stops(candidates, 400.0, 500.0, MPG)
        self.assertTrue(plan.feasible)
        first = next(stop for stop in plan.stops if stop.mile_marker == 0)
        self.assertAlmostEqual(first.gallons, 10.0, places=3)  # 100 mi / 10 mpg
        self.assertAlmostEqual(plan.total_cost_usd, 10 * 5.00 + 30 * 2.00, places=2)

    def test_fills_up_when_nothing_cheaper_is_reachable(self) -> None:
        # Cheap now, dearer later: leave with a full tank.
        candidates = [make_candidate(0, 2.00), make_candidate(400, 5.00)]
        plan = plan_fuel_stops(candidates, 800.0, 500.0, MPG)
        self.assertTrue(plan.feasible)
        first = next(stop for stop in plan.stops if stop.mile_marker == 0)
        self.assertAlmostEqual(first.gallons, 50.0, places=3)  # full 500 mi tank

    def test_reports_infeasible_when_a_gap_exceeds_range(self) -> None:
        candidates = [make_candidate(0, 3.00), make_candidate(900, 3.00)]
        plan = plan_fuel_stops(candidates, 1000.0, 500.0, MPG)
        self.assertFalse(plan.feasible)
        self.assertIn("gap", plan.notes[0].lower())

    def test_reports_infeasible_with_no_stations(self) -> None:
        plan = plan_fuel_stops([], 300.0, 500.0, MPG)
        self.assertFalse(plan.feasible)

    def test_matches_brute_force_on_random_routes(self) -> None:
        rng = random.Random(20261230)
        checked = 0

        for _ in range(300):
            range_miles = rng.choice([100, 150, 200])
            count = rng.randint(2, 7)
            spacing = rng.randint(20, range_miles)
            positions = [0]
            for _ in range(count - 1):
                positions.append(positions[-1] + rng.randint(10, spacing))
            total = positions[-1] + rng.randint(10, range_miles)
            prices = [round(rng.uniform(2.5, 5.5), 2) for _ in positions]

            candidates = [
                make_candidate(float(mile), price, opis_id=index + 1)
                for index, (mile, price) in enumerate(zip(positions, prices))
            ]
            # The optimizer collapses stations closer than half a mile and
            # folds the origin window; keep instances where neither applies
            # so the two are solving the same problem.
            window = min(range_miles * 0.1, 50.0)
            if any(0 < mile <= window for mile in positions):
                continue
            if any(b - a < 1 for a, b in zip(positions, positions[1:])):
                continue

            plan = plan_fuel_stops(candidates, float(total), float(range_miles), MPG)
            expected = brute_force_min_cost(positions, prices, total, range_miles)

            if expected == math.inf:
                self.assertFalse(plan.feasible)
                continue

            self.assertTrue(plan.feasible, msg=f"positions={positions} prices={prices}")
            # The plan rounds to whole cents for presentation, so allow a
            # cent of slack against the unrounded reference figure.
            self.assertAlmostEqual(
                plan.total_cost_usd, expected, delta=0.011,
                msg=f"positions={positions} prices={prices} total={total} C={range_miles}",
            )
            checked += 1

        self.assertGreater(checked, 100, "too few instances actually compared")
