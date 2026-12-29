"""
Attach coordinates to every imported station.

This is a one-off developer command, not something the API ever runs. It
needs network access; the result is exported to data/stations.csv and
committed, so deployments load coordinates with zero external calls.

Strategy
--------
1. Census Gazetteer place centroid, offline and public domain. Places
   ~95% of stations.
2. Nominatim for the remainder -- a few hundred distinct unincorporated
   communities (Hope Hull AL, Breezewood PA) that are absent from the
   place file. Throttled to one request per second per Nominatim policy.

Street-level geocoding was tried and abandoned: the CSV's address column
holds interchange descriptions ("I-44, EXIT 283 & US-69"), and a probe of
40 of them against the Census batch geocoder returned a single match.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from fuel.infrastructure import gazetteer
from fuel.infrastructure.models import GeocodePrecision, GeocodeSource, Station
from fuel.infrastructure.providers.nominatim import NominatimGeocoder

DATA_DIR = Path(settings.BASE_DIR) / "data"
CACHE_DIR = DATA_DIR / "_cache"


class Command(BaseCommand):
    help = "Geocode stations via the Census Gazetteer, then Nominatim."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--skip-nominatim",
            action="store_true",
            help="Gazetteer only. Fast, offline, leaves ~5% unplaced.",
        )
        parser.add_argument(
            "--export",
            type=Path,
            default=DATA_DIR / "stations.csv",
            help="Where to write the geocoded dataset.",
        )
        parser.add_argument(
            "--limit-nominatim",
            type=int,
            default=0,
            help="Cap Nominatim lookups (0 = no cap). Useful for a dry run.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        total = Station.objects.count()
        if not total:
            self.stderr.write("No stations. Run import_prices first.")
            return

        placed_by_gazetteer = self._apply_gazetteer()
        placed_by_nominatim = 0
        if not options["skip_nominatim"]:
            placed_by_nominatim = self._apply_nominatim(options["limit_nominatim"])

        unplaced = Station.objects.filter(latitude__isnull=True).count()
        self.stdout.write(
            self.style.SUCCESS(
                f"Geocoded {total - unplaced}/{total} stations "
                f"(gazetteer {placed_by_gazetteer}, nominatim {placed_by_nominatim}, "
                f"unplaced {unplaced})."
            )
        )

        self._export(options["export"])

    # ------------------------------------------------------------------
    def _apply_gazetteer(self) -> int:
        archive = CACHE_DIR / "census_gazetteer_places.zip"
        self.stdout.write("Fetching Census Gazetteer place file...")
        gazetteer.download(archive)
        index = gazetteer.build_index(archive)
        self.stdout.write(f"  index holds {len(index)} place keys")

        pending = list(Station.objects.filter(latitude__isnull=True))
        updated = []
        for station in pending:
            point = gazetteer.lookup(index, station.city, station.state)
            if point is None:
                continue
            station.latitude, station.longitude = point
            station.geocode_source = GeocodeSource.GAZETTEER
            station.geocode_precision = GeocodePrecision.CITY
            updated.append(station)

        self._bulk_save(updated)
        self.stdout.write(f"  gazetteer placed {len(updated)} stations")
        return len(updated)

    def _apply_nominatim(self, limit: int) -> int:
        pending = list(Station.objects.filter(latitude__isnull=True))
        if not pending:
            return 0

        # One lookup per distinct city, not per station: the 300-odd
        # unplaced rows collapse to roughly 200 distinct places.
        by_city: dict[tuple[str, str], list[Station]] = {}
        for station in pending:
            by_city.setdefault((station.city, station.state), []).append(station)

        targets = list(by_city.items())
        if limit:
            targets = targets[:limit]

        self.stdout.write(
            f"Nominatim: {len(targets)} distinct places "
            f"(~{len(targets)}s at 1 req/sec)..."
        )

        geocoder = NominatimGeocoder()
        updated: list[Station] = []
        for index, ((city, state), stations) in enumerate(targets, start=1):
            place = geocoder.geocode(f"{city}, {state}, USA")
            if place is None:
                continue
            for station in stations:
                station.latitude = place.point.latitude
                station.longitude = place.point.longitude
                station.geocode_source = GeocodeSource.NOMINATIM
                station.geocode_precision = GeocodePrecision.CITY
                updated.append(station)
            if index % 25 == 0:
                self.stdout.write(f"  {index}/{len(targets)}")

        self._bulk_save(updated)
        self.stdout.write(f"  nominatim placed {len(updated)} stations")
        return len(updated)

    @staticmethod
    def _bulk_save(stations: list[Station]) -> None:
        if not stations:
            return
        with transaction.atomic():
            Station.objects.bulk_update(
                stations,
                ["latitude", "longitude", "geocode_source", "geocode_precision"],
                batch_size=500,
            )

    def _export(self, path: Path) -> None:
        import csv

        path.parent.mkdir(parents=True, exist_ok=True)
        fields = [
            "opis_id", "name", "address", "city", "state", "rack_id",
            "retail_price", "price_samples", "price_min", "price_max",
            "latitude", "longitude", "geocode_source", "geocode_precision",
        ]
        rows = Station.objects.filter(latitude__isnull=False).order_by("opis_id")
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(fields)
            for station in rows.iterator(chunk_size=1000):
                writer.writerow([getattr(station, field) for field in fields])
        self.stdout.write(self.style.SUCCESS(f"Exported {rows.count()} stations -> {path}"))
