"""
Load the OPIS fuel price CSV into the Station table.

The CSV is not a clean list of stations. Two problems are handled here:

1. Duplicate OPIS ids. 8,151 rows collapse to 6,738 stations; a station
   recurs with several retail prices and no timestamps to order them by.
2. Non-US rows. 620 rows are Canadian provinces, which the assignment's
   "both within the USA" constraint excludes.

Price choice
------------
Repeated rows are treated as independent observations of one station's
price, and the MEAN is stored as the representative value.

Taking the minimum -- which is the obvious shortcut -- biases the
optimizer: a station observed six times gets six chances to produce a low
outlier, while a station observed once does not. That makes frequently
sampled stations look systematically cheaper than they are and pulls the
route toward them for no real reason.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from fuel.domain.constants import US_STATE_CODES
from fuel.infrastructure.models import Station

DEFAULT_CSV = Path(settings.BASE_DIR).parent / "fuel-prices-for-be-assessment.csv"


class Command(BaseCommand):
    help = "Import the OPIS fuel price CSV into the Station table."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--csv",
            type=Path,
            default=DEFAULT_CSV,
            help=f"Path to the price CSV (default: {DEFAULT_CSV}).",
        )
        parser.add_argument(
            "--if-empty",
            action="store_true",
            help="Do nothing when the Station table already has rows.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        path: Path = options["csv"]

        if options["if_empty"] and Station.objects.exists():
            self.stdout.write("Station table already populated; skipping import.")
            return

        if not path.exists():
            raise CommandError(f"CSV not found: {path}")

        rows = self._read(path)
        grouped, skipped_non_us, skipped_bad = self._group(rows)
        created = self._write(grouped)

        self.stdout.write(
            self.style.SUCCESS(
                f"Imported {created} stations from {len(rows)} rows "
                f"(skipped {skipped_non_us} non-US, {skipped_bad} malformed)."
            )
        )

    # ------------------------------------------------------------------
    def _read(self, path: Path) -> list[dict[str, str]]:
        # utf-8-sig strips the BOM this file ships with.
        with path.open(newline="", encoding="utf-8-sig") as handle:
            return list(csv.DictReader(handle))

    def _group(
        self, rows: list[dict[str, str]]
    ) -> tuple[dict[int, list[dict[str, Any]]], int, int]:
        grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
        skipped_non_us = 0
        skipped_bad = 0

        for row in rows:
            state = (row.get("State") or "").strip().upper()
            if state not in US_STATE_CODES:
                skipped_non_us += 1
                continue
            try:
                opis_id = int((row.get("OPIS Truckstop ID") or "").strip())
                price = Decimal((row.get("Retail Price") or "").strip())
            except (ValueError, ArithmeticError):
                skipped_bad += 1
                continue
            if price <= 0:
                skipped_bad += 1
                continue

            rack_raw = (row.get("Rack ID") or "").strip()
            grouped[opis_id].append(
                {
                    "name": (row.get("Truckstop Name") or "").strip(),
                    "address": (row.get("Address") or "").strip(),
                    "city": (row.get("City") or "").strip(),
                    "state": state,
                    "rack_id": int(rack_raw) if rack_raw.isdigit() else None,
                    "price": price,
                }
            )

        return grouped, skipped_non_us, skipped_bad

    def _write(self, grouped: dict[int, list[dict[str, Any]]]) -> int:
        stations = []
        for opis_id, entries in grouped.items():
            prices = [entry["price"] for entry in entries]
            mean = sum(prices) / Decimal(len(prices))

            # Name spellings vary across duplicate rows ("PILOT #1243" vs
            # "PILOT TRAVEL CENTER #1243"); keep the most descriptive one.
            canonical = max(entries, key=lambda entry: len(entry["name"]))

            stations.append(
                Station(
                    opis_id=opis_id,
                    name=canonical["name"][:128],
                    address=canonical["address"][:256],
                    city=canonical["city"][:96],
                    state=canonical["state"],
                    rack_id=canonical["rack_id"],
                    retail_price=mean.quantize(Decimal("0.00000001")),
                    price_samples=len(entries),
                    price_min=min(prices),
                    price_max=max(prices),
                )
            )

        with transaction.atomic():
            Station.objects.all().delete()
            Station.objects.bulk_create(stations, batch_size=1000)

        return len(stations)
