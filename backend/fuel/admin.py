"""Admin registration, so the imported dataset can be browsed during review."""

from django.contrib import admin

from fuel.infrastructure.models import GeocodeCache, Station


@admin.register(Station)
class StationAdmin(admin.ModelAdmin):
    list_display = (
        "opis_id", "name", "city", "state",
        "retail_price", "price_samples", "geocode_precision",
    )
    list_filter = ("state", "geocode_source", "geocode_precision")
    search_fields = ("name", "city", "address", "opis_id")
    ordering = ("state", "city")


@admin.register(GeocodeCache)
class GeocodeCacheAdmin(admin.ModelAdmin):
    list_display = ("query", "latitude", "longitude", "provider", "hit_count")
    search_fields = ("query",)
