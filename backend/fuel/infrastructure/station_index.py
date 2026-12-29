"""
Every station, in memory, as numpy arrays.

6,626 stations is about a megabyte of coordinates. Holding the whole set
in two arrays and scanning it with numpy is faster than any database
round trip, and removes PostGIS from the install instructions entirely.

The index is built once, lazily, on first use. It is loaded lazily rather
than in AppConfig.ready() because ready() also runs for migrate and for
collectstatic, where the table may not exist yet.
"""

from __future__ import annotations

import logging
import threading

import numpy as np

from fuel.domain import corridor
from fuel.domain.entities import GeoPoint, Station

logger = logging.getLogger(__name__)


class StationIndex:
    """Parallel arrays plus the domain objects they describe."""

    __slots__ = ("points", "prices", "stations", "cell_index")

    def __init__(
        self, points: np.ndarray, prices: np.ndarray, stations: list[Station]
    ) -> None:
        self.points = points
        self.prices = prices
        self.stations = stations
        # Built once here so no request ever pays for it.
        self.cell_index = corridor.build_cell_index(points)

    def __len__(self) -> int:
        return len(self.stations)

    @classmethod
    def from_database(cls) -> "StationIndex":
        from fuel.infrastructure.models import Station as StationRow

        rows = list(
            StationRow.objects.filter(
                latitude__isnull=False, longitude__isnull=False
            ).values(
                "opis_id", "name", "address", "city", "state",
                "retail_price", "latitude", "longitude",
            )
        )

        stations = [
            Station(
                opis_id=row["opis_id"],
                name=row["name"],
                address=row["address"],
                city=row["city"],
                state=row["state"],
                price_per_gallon=float(row["retail_price"]),
                point=GeoPoint(row["latitude"], row["longitude"]),
            )
            for row in rows
        ]

        points = np.array(
            [[row["latitude"], row["longitude"]] for row in rows], dtype=float
        ).reshape(-1, 2)
        prices = np.array(
            [float(row["retail_price"]) for row in rows], dtype=float
        )

        logger.info("Station index built: %d stations", len(stations))
        return cls(points=points, prices=prices, stations=stations)

    def all_stations(self) -> list[Station]:
        """Satisfies StationRepositoryPort."""
        return self.stations


_index: StationIndex | None = None
_lock = threading.Lock()


def get_station_index() -> StationIndex:
    global _index
    if _index is None:
        with _lock:
            if _index is None:
                _index = StationIndex.from_database()
    return _index


def invalidate() -> None:
    """Drop the cached index. Used by tests and after a data reload."""
    global _index
    with _lock:
        _index = None
