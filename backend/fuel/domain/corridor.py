"""
Turn a route plus a pile of stations into a one-dimensional problem.

This is the step that makes the whole thing fast. A route is a polyline;
stations are scattered points. Once every nearby station is projected onto
the route and labelled with how far along it sits, choosing where to refuel
stops being geography and becomes a line with prices on it -- which the
optimizer can solve in a single pass.

No spatial database is involved. 6,626 stations is about a megabyte of
coordinates, so a vectorised numpy pass beats a PostGIS round trip and
removes an install step for anyone running this.
"""

from __future__ import annotations

import numpy as np

from fuel.domain.constants import EARTH_RADIUS_MILES


def haversine_miles(
    lat1: np.ndarray, lon1: np.ndarray, lat2: np.ndarray, lon2: np.ndarray
) -> np.ndarray:
    """Great-circle distance in miles. Broadcasts, so it vectorises."""
    phi1 = np.radians(lat1)
    phi2 = np.radians(lat2)
    delta_phi = phi2 - phi1
    delta_lambda = np.radians(lon2 - lon1)

    inner = (
        np.sin(delta_phi / 2.0) ** 2
        + np.cos(phi1) * np.cos(phi2) * np.sin(delta_lambda / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_MILES * np.arcsin(np.sqrt(np.clip(inner, 0.0, 1.0)))


def cumulative_miles(coordinates: np.ndarray) -> np.ndarray:
    """Distance along the route at each vertex. coordinates is (N, 2) lat/lon."""
    if len(coordinates) < 2:
        return np.zeros(len(coordinates), dtype=float)

    legs = haversine_miles(
        coordinates[:-1, 0], coordinates[:-1, 1],
        coordinates[1:, 0], coordinates[1:, 1],
    )
    return np.concatenate([[0.0], np.cumsum(legs)])


def resample(
    coordinates: np.ndarray, cumulative: np.ndarray, step_miles: float = 2.0
) -> tuple[np.ndarray, np.ndarray]:
    """Thin the polyline to roughly one point every step_miles.

    OSRM returns thousands of vertices, densely packed around junctions.
    Testing every station against every vertex is wasted work when the
    corridor radius is measured in miles, so the route is thinned first.
    The endpoints are always kept.
    """
    if len(coordinates) <= 2:
        return coordinates, cumulative

    total = float(cumulative[-1])
    if total <= 0:
        return coordinates[:1], cumulative[:1]

    wanted = np.arange(0.0, total, max(step_miles, 0.1))
    indices = np.searchsorted(cumulative, wanted, side="left")
    indices = np.clip(indices, 0, len(coordinates) - 1)
    indices = np.unique(np.append(indices, len(coordinates) - 1))

    return coordinates[indices], cumulative[indices]


# Roughly 35 miles at mid latitudes: comfortably wider than any corridor
# radius worth using, so one ring of neighbouring cells is always enough.
CELL_DEGREES = 0.5


def build_cell_index(
    points: np.ndarray, cell_degrees: float = CELL_DEGREES
) -> dict[tuple[int, int], np.ndarray]:
    """Bucket stations into a coarse lat/lon grid.

    Built once per process and reused. Without it, a coast-to-coast route
    has a bounding box covering the entire country, so a box prefilter
    discards almost nothing and the match degrades into a 7 million
    element distance matrix.
    """
    if len(points) == 0:
        return {}

    cells = np.floor(points / cell_degrees).astype(int)
    index: dict[tuple[int, int], list[int]] = {}
    for position, (row, column) in enumerate(cells):
        index.setdefault((int(row), int(column)), []).append(position)
    return {key: np.array(value, dtype=int) for key, value in index.items()}


def _candidates_from_grid(
    cell_index: dict[tuple[int, int], np.ndarray],
    samples: np.ndarray,
    radius_miles: float,
    cell_degrees: float = CELL_DEGREES,
) -> np.ndarray:
    """Station indices in any cell the route passes through, plus neighbours."""
    rings = max(1, int(np.ceil((radius_miles / 69.0) / cell_degrees)))
    touched = {
        (int(row), int(column))
        for row, column in np.floor(samples / cell_degrees).astype(int)
    }

    wanted: set[tuple[int, int]] = set()
    for row, column in touched:
        for row_offset in range(-rings, rings + 1):
            for column_offset in range(-rings, rings + 1):
                wanted.add((row + row_offset, column + column_offset))

    blocks = [cell_index[key] for key in wanted if key in cell_index]
    if not blocks:
        return np.empty(0, dtype=int)
    return np.unique(np.concatenate(blocks))


def project_stations(
    samples: np.ndarray,
    sample_miles: np.ndarray,
    station_points: np.ndarray,
    radius_miles: float,
    cell_index: dict[tuple[int, int], np.ndarray] | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Find stations inside the corridor and place them along the route.

    Returns (station_indices, mile_marker, detour_miles), sorted by
    mile_marker.

    Candidates are narrowed first -- by the grid index when one is
    supplied, otherwise by a bounding box -- so the distance matrix is
    built only for stations that could plausibly qualify.
    """
    if len(samples) == 0 or len(station_points) == 0:
        empty_int = np.empty(0, dtype=int)
        empty_float = np.empty(0, dtype=float)
        return empty_int, empty_float, empty_float

    if cell_index is not None:
        in_box = _candidates_from_grid(cell_index, samples, radius_miles)
        if in_box.size == 0:
            empty_int = np.empty(0, dtype=int)
            empty_float = np.empty(0, dtype=float)
            return empty_int, empty_float, empty_float
        return _match(samples, sample_miles, station_points, radius_miles, in_box)

    # One degree of latitude is ~69 miles; longitude shrinks with latitude.
    lat_pad = radius_miles / 69.0
    mean_lat = float(np.mean(samples[:, 0]))
    lon_pad = radius_miles / max(69.0 * np.cos(np.radians(mean_lat)), 1e-6)

    lat_lo = samples[:, 0].min() - lat_pad
    lat_hi = samples[:, 0].max() + lat_pad
    lon_lo = samples[:, 1].min() - lon_pad
    lon_hi = samples[:, 1].max() + lon_pad

    in_box = np.where(
        (station_points[:, 0] >= lat_lo)
        & (station_points[:, 0] <= lat_hi)
        & (station_points[:, 1] >= lon_lo)
        & (station_points[:, 1] <= lon_hi)
    )[0]
    if in_box.size == 0:
        empty_int = np.empty(0, dtype=int)
        empty_float = np.empty(0, dtype=float)
        return empty_int, empty_float, empty_float

    return _match(samples, sample_miles, station_points, radius_miles, in_box)


def _match(
    samples: np.ndarray,
    sample_miles: np.ndarray,
    station_points: np.ndarray,
    radius_miles: float,
    in_box: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Exact nearest-sample distance for a narrowed candidate set."""
    candidates = station_points[in_box]

    # Distance from every candidate to every route sample, in chunks so a
    # long route against a dense state does not allocate a huge matrix.
    best_distance = np.full(len(candidates), np.inf)
    best_sample = np.zeros(len(candidates), dtype=int)

    chunk = max(1, int(4_000_000 / max(len(samples), 1)))
    for start in range(0, len(candidates), chunk):
        block = candidates[start : start + chunk]
        distances = haversine_miles(
            block[:, 0][:, None], block[:, 1][:, None],
            samples[None, :, 0], samples[None, :, 1],
        )
        nearest = np.argmin(distances, axis=1)
        minimum = distances[np.arange(len(block)), nearest]
        best_distance[start : start + chunk] = minimum
        best_sample[start : start + chunk] = nearest

    within = np.where(best_distance <= radius_miles)[0]
    if within.size == 0:
        empty_int = np.empty(0, dtype=int)
        empty_float = np.empty(0, dtype=float)
        return empty_int, empty_float, empty_float

    station_indices = in_box[within]
    mile_marker = sample_miles[best_sample[within]]
    detour = best_distance[within]

    order = np.argsort(mile_marker, kind="stable")
    return station_indices[order], mile_marker[order], detour[order]
