"""
Persistence models.

These live in the infrastructure layer because they are a storage detail.
The domain layer works with plain dataclasses (see fuel/domain/entities.py)
and never imports anything from here.
"""

from __future__ import annotations

from django.db import models


class GeocodeSource(models.TextChoices):
    CENSUS = "census", "US Census (street level)"
    GAZETTEER = "gazetteer", "US Census Gazetteer (city centroid)"
    NOMINATIM = "nominatim", "Nominatim"
    NONE = "none", "Not geocoded"


class GeocodePrecision(models.TextChoices):
    STREET = "street", "Street / rooftop"
    CITY = "city", "City centroid"
    UNKNOWN = "unknown", "Unknown"


class Station(models.Model):
    """One truck stop, deduplicated by OPIS id.

    The source CSV holds 8,151 rows but only 6,738 distinct OPIS ids: a
    station recurs with several retail prices and no timestamps. Those rows
    are collapsed on import -- see the import_prices command for how the
    representative price is chosen.
    """

    opis_id = models.PositiveIntegerField(unique=True, db_index=True)
    name = models.CharField(max_length=128)
    address = models.CharField(max_length=256, blank=True)
    city = models.CharField(max_length=96)
    state = models.CharField(max_length=2, db_index=True)
    rack_id = models.PositiveIntegerField(null=True, blank=True)

    # Retail price in USD per gallon. Decimal because it is money, and the
    # source carries eight decimal places that are preserved rather than
    # rounded away on import.
    retail_price = models.DecimalField(max_digits=12, decimal_places=8)
    price_samples = models.PositiveSmallIntegerField(
        default=1, help_text="How many CSV rows were averaged into retail_price."
    )
    price_min = models.DecimalField(max_digits=12, decimal_places=8, null=True)
    price_max = models.DecimalField(max_digits=12, decimal_places=8, null=True)

    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    geocode_source = models.CharField(
        max_length=16, choices=GeocodeSource.choices, default=GeocodeSource.NONE
    )
    geocode_precision = models.CharField(
        max_length=16, choices=GeocodePrecision.choices, default=GeocodePrecision.UNKNOWN
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["state", "city", "name"]
        indexes = [
            models.Index(fields=["latitude", "longitude"]),
            models.Index(fields=["retail_price"]),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.city}, {self.state}) ${self.retail_price}"

    @property
    def is_geocoded(self) -> bool:
        return self.latitude is not None and self.longitude is not None


class GeocodeCache(models.Model):
    """Resolved coordinates for a free-text place name.

    Start and finish inputs repeat heavily across requests ("Dallas, TX"),
    so caching them in the database drops the cold-path external call count
    from three to one.
    """

    query = models.CharField(max_length=255, unique=True, db_index=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    display_name = models.CharField(max_length=512, blank=True)
    provider = models.CharField(max_length=32, default="nominatim")
    hit_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "geocode cache entries"

    def __str__(self) -> str:
        return f"{self.query} -> ({self.latitude}, {self.longitude})"
