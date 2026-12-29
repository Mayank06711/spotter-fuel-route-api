"""
Load the geocoded station dataset shipped with the repository.

This is the command deployments run. It reads data/stations.csv -- which
already carries coordinates -- so starting the service needs no network
access, no geocoding and no copy of the original assessment CSV.

import_prices and geocode_stations are the developer-side pair that
produce that file; this is the consumer.
"""

from __future__ import annotations

import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from fuel.infrastructure.models import Station

DEFAULT_DATASET = Path(settings.BASE_DIR) / "data" / "stations.csv"


class Command(BaseCommand):
    help = "Load the geocoded station dataset from data/stations.csv."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--path", type=Path, default=DEFAULT_DATASET)
        parser.add_argument(
            "--if-empty",
            action="store_true",
            help="Do nothing when the Station table already has rows.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        path: Path = options["path"]

        if options["if_empty"] and Station.objects.exists():
            self.stdout.write("Stations already loaded; skipping.")
            return

        if not path.exists():
            raise CommandError(
                f"Dataset not found: {path}. Run import_prices and "
                f"geocode_stations to regenerate it."
            )

        stations: list[Station] = []
        skipped = 0

        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                try:
                    stations.append(
                        Station(
                            opis_id=int(row["opis_id"]),
                            name=row["name"][:128],
                            address=row["address"][:256],
                            city=row["city"][:96],
                            state=row["state"][:2],
                            rack_id=int(row["rack_id"]) if row["rack_id"] else None,
                            retail_price=Decimal(row["retail_price"]),
                            price_samples=int(row["price_samples"] or 1),
                            price_min=self._decimal_or_none(row.get("price_min")),
                            price_max=self._decimal_or_none(row.get("price_max")),
                            latitude=float(row["latitude"]),
                            longitude=float(row["longitude"]),
                            geocode_source=row.get("geocode_source", "none"),
                            geocode_precision=row.get("geocode_precision", "unknown"),
                        )
                    )
                except (KeyError, ValueError, InvalidOperation, TypeError):
                    skipped += 1

        with transaction.atomic():
            Station.objects.all().delete()
            Station.objects.bulk_create(stations, batch_size=1000)

        self.stdout.write(
            self.style.SUCCESS(
                f"Loaded {len(stations)} stations from {path.name}"
                + (f" ({skipped} rows skipped)" if skipped else "")
            )
        )

    @staticmethod
    def _decimal_or_none(value: str | None) -> Decimal | None:
        if not value:
            return None
        try:
            return Decimal(value)
        except InvalidOperation:
            return None
