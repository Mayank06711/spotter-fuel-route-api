"""Request validation.

DRF serializers are used for input, where the validation and the error
envelope are worth having. Responses are built by presenters.py instead:
the payload shape is dictated by the polyline and GeoJSON conventions
rather than by a model, and a serializer would add a copy of a 9,000
vertex geometry for no benefit.
"""

from __future__ import annotations

from django.conf import settings
from rest_framework import serializers

from fuel.domain.entities import GeoPoint

GEOMETRY_FORMATS = ("polyline", "geojson")
GEOMETRY_QUALITIES = ("overview", "high")


class PlaceField(serializers.Field):
    """A start or finish, given as text or as coordinates.

    Accepts any of:
        "Dallas, TX"
        {"latitude": 32.77, "longitude": -96.79}
        [-96.79, 32.77]          GeoJSON order: longitude first

    Supplying coordinates skips geocoding, which takes a cold request down
    to a single external call.
    """

    def to_internal_value(self, data) -> dict:
        if isinstance(data, str):
            text = data.strip()
            if not text:
                self.fail("blank_place")
            return {"text": text, "point": None}

        if isinstance(data, dict):
            latitude = data.get("latitude", data.get("lat"))
            longitude = data.get("longitude", data.get("lng", data.get("lon")))
            return {"text": data.get("name", ""), "point": self._point(latitude, longitude)}

        if isinstance(data, (list, tuple)) and len(data) == 2:
            longitude, latitude = data
            return {"text": "", "point": self._point(latitude, longitude)}

        self.fail("bad_place")

    def to_representation(self, value):  # pragma: no cover - input only
        return value

    def _point(self, latitude, longitude) -> GeoPoint:
        try:
            latitude = float(latitude)
            longitude = float(longitude)
        except (TypeError, ValueError):
            self.fail("bad_coordinates")
        if not (-90.0 <= latitude <= 90.0) or not (-180.0 <= longitude <= 180.0):
            self.fail("out_of_range")
        return GeoPoint(latitude, longitude)

    default_error_messages = {
        "blank_place": "This cannot be empty.",
        "bad_place": (
            "Give a place name, {\"latitude\": .., \"longitude\": ..}, "
            "or [longitude, latitude]."
        ),
        "bad_coordinates": "Latitude and longitude must be numbers.",
        "out_of_range": "Latitude must be -90..90 and longitude -180..180.",
    }


class RouteRequestSerializer(serializers.Serializer):
    start = PlaceField(help_text="Start location: name or coordinates.")
    finish = PlaceField(help_text="Finish location: name or coordinates.")

    geometry = serializers.ChoiceField(
        choices=GEOMETRY_FORMATS,
        default="polyline",
        help_text="polyline (encoded, compact) or geojson.",
    )
    quality = serializers.ChoiceField(
        choices=GEOMETRY_QUALITIES,
        default="overview",
        help_text="overview thins the geometry; high returns every vertex.",
    )

    # Overrides, mainly so the vehicle model can be questioned without a
    # code change.
    range_miles = serializers.FloatField(required=False, min_value=1, max_value=5000)
    mpg = serializers.FloatField(required=False, min_value=0.1, max_value=200)
    corridor_miles = serializers.FloatField(required=False, min_value=0.5, max_value=100)

    def validated_vehicle(self) -> tuple[float, float, float]:
        data = self.validated_data
        return (
            data.get("range_miles") or settings.VEHICLE_RANGE_MILES,
            data.get("mpg") or settings.VEHICLE_MPG,
            data.get("corridor_miles") or settings.CORRIDOR_RADIUS_MILES,
        )
