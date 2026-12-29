"""
Where to buy fuel, and how much, for the least money.

This is the gas station problem. Once corridor.py has labelled every
nearby station with how far along the route it sits, the geography is
gone and what remains is a line with prices on it.

The algorithm
-------------
Stand at a station. Look ahead as far as a full tank reaches.

  - If anything cheaper is in reach, buy only enough to get to the
    nearest cheaper one. Paying today's higher price for fuel you could
    buy cheaper in an hour is waste.
  - If nothing cheaper is in reach, this is the cheapest fuel you will
    see for a while: fill the tank, then drive to the cheapest station
    still in reach.

That is optimal, not a heuristic, when fuel can be bought by the gallon.
The usual proof is an exchange argument: any purchase the rule declines
can be swapped for a cheaper one later without breaking the range
constraint.

The destination is modelled as a station selling fuel at $0. It is
therefore always "cheaper than here", so the moment the finish line comes
within range the rule buys just enough to coast in and stops. Termination
needs no special case.

Fuel model
----------
The tank starts EMPTY at the origin and the origin is a real station: the
cheapest one inside the corridor near the start. The alternative --
starting with a free full tank -- makes any trip under 500 miles cost
exactly $0, which answers "total money spent on fuel" with a number that
is technically arguable and practically useless.

Consequence: total gallons always equals total miles / MPG, which is what
the question actually asks for.
"""

from __future__ import annotations

from dataclasses import dataclass

from fuel.domain.entities import CandidateStation, FuelStop

# Purchases below this many gallons are rounding noise, not a stop worth making.
_NEGLIGIBLE_GALLONS = 0.01


@dataclass(frozen=True, slots=True)
class FuelPlan:
    stops: tuple[FuelStop, ...]
    total_gallons: float
    total_cost_usd: float
    feasible: bool
    notes: tuple[str, ...]


def _next_cheaper_indices(prices: list[float]) -> list[int | None]:
    """For each position, the nearest later position with a strictly lower price.

    Monotonic stack, O(n). The naive version is a nested scan, which turns
    quadratic on a cross-country corridor holding a thousand stations.
    """
    result: list[int | None] = [None] * len(prices)
    stack: list[int] = []
    for index, price in enumerate(prices):
        while stack and prices[stack[-1]] > price:
            result[stack.pop()] = index
        stack.append(index)
    return result


def plan_fuel_stops(
    candidates: list[CandidateStation],
    total_miles: float,
    range_miles: float,
    miles_per_gallon: float,
) -> FuelPlan:
    """Choose fuel stops and quantities for one route."""
    notes: list[str] = []

    if total_miles <= 0:
        return FuelPlan((), 0.0, 0.0, True, ("Start and finish are the same place.",))
    if range_miles <= 0 or miles_per_gallon <= 0:
        return FuelPlan((), 0.0, 0.0, False, ("Vehicle range and MPG must be positive.",))
    if not candidates:
        return FuelPlan(
            (), 0.0, 0.0, False,
            ("No fuel stations found within the search corridor of this route.",),
        )

    ordered = sorted(candidates, key=lambda item: item.mile_marker)

    # Collapse stations sitting almost on top of each other, keeping the
    # cheapest. Dense metro corridors otherwise contribute dozens of
    # near-identical nodes that cannot change the answer.
    collapsed: list[CandidateStation] = []
    for candidate in ordered:
        if collapsed and abs(candidate.mile_marker - collapsed[-1].mile_marker) < 0.5:
            if candidate.station.price_per_gallon < collapsed[-1].station.price_per_gallon:
                collapsed[-1] = candidate
            continue
        collapsed.append(candidate)

    # The origin is a fuel stop. The driver fills before setting off, at the
    # cheapest station within reach of the start, so a node is placed at mile
    # zero carrying that station's price.
    #
    # The node sits at mile zero rather than at the station's true position:
    # moving the station forward instead would hand the vehicle free range it
    # does not have. Stations inside the window are then dropped, since the
    # cheapest of them is already represented here.
    origin_window = min(range_miles * 0.1, 50.0)
    near_origin = [c for c in collapsed if c.mile_marker <= origin_window]
    if near_origin:
        origin = min(near_origin, key=lambda c: c.station.price_per_gallon)
        tail = [c for c in collapsed if c.mile_marker > origin_window]
        nodes = [CandidateStation(origin.station, 0.0, origin.detour_miles), *tail]
    else:
        # This happens more often than it sounds. The dataset is truck stops,
        # which sit on interstates rather than in city centres: there is no
        # station within 60 miles of downtown Los Angeles. The departure fill
        # is then priced from the first station the route reaches, and the
        # note says so rather than letting the output imply a stop that is
        # hundreds of miles from where it claims to be.
        first = collapsed[0]
        notes.append(
            f"No truck stop within {origin_window:.0f} miles of the start. "
            f"The departure fill is priced from {first.station.name} "
            f"({first.station.city}, {first.station.state}), the first station "
            f"on the route at mile {first.mile_marker:.0f}."
        )
        nodes = [
            CandidateStation(first.station, 0.0, first.detour_miles),
            *collapsed[1:],
        ]

    positions = [node.mile_marker for node in nodes] + [total_miles]
    prices = [node.station.price_per_gallon for node in nodes] + [0.0]
    destination = len(nodes)

    next_cheaper = _next_cheaper_indices(prices)

    purchased_miles = [0.0] * len(nodes)
    fuel = 0.0
    current = 0

    while current != destination:
        horizon = positions[current] + range_miles

        # Furthest node reachable on a full tank.
        reach = current
        while reach + 1 <= destination and positions[reach + 1] <= horizon:
            reach += 1

        if reach == current:
            gap = positions[current + 1] - positions[current]
            return FuelPlan(
                (), 0.0, 0.0, False,
                (
                    f"No station within the {range_miles:.0f} mile range between "
                    f"mile {positions[current]:.0f} and mile "
                    f"{positions[current + 1]:.0f} (a {gap:.0f} mile gap).",
                ),
            )

        target = next_cheaper[current]
        if target is not None and target <= reach:
            # Something cheaper is in reach: buy only enough to get there.
            needed = positions[target] - positions[current]
            buy = max(0.0, needed - fuel)
        else:
            # Nothing cheaper in reach: fill up here, then go to the
            # cheapest station still reachable.
            buy = range_miles - fuel
            window = range(current + 1, reach + 1)
            target = min(window, key=lambda index: prices[index])
            needed = positions[target] - positions[current]

        purchased_miles[current] += buy
        fuel = fuel + buy - needed
        if fuel < -1e-9:  # pragma: no cover - guarded by the reach check
            return FuelPlan((), 0.0, 0.0, False, ("Ran out of fuel between stations.",))
        fuel = max(fuel, 0.0)
        current = target

    stops: list[FuelStop] = []
    total_gallons = 0.0
    total_cost = 0.0

    for index, node in enumerate(nodes):
        gallons = purchased_miles[index] / miles_per_gallon
        if gallons < _NEGLIGIBLE_GALLONS:
            continue
        price = node.station.price_per_gallon
        cost = gallons * price
        total_gallons += gallons
        total_cost += cost
        stops.append(
            FuelStop(
                station=node.station,
                is_departure_fill=(index == 0),
                mile_marker=round(node.mile_marker, 2),
                detour_miles=round(node.detour_miles, 2),
                gallons=round(gallons, 3),
                price_per_gallon=round(price, 4),
                cost_usd=round(cost, 2),
            )
        )

    return FuelPlan(
        stops=tuple(stops),
        total_gallons=round(total_gallons, 3),
        total_cost_usd=round(total_cost, 2),
        feasible=True,
        notes=tuple(notes),
    )
