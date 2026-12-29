"""HTTP entrypoints. These stay thin: parse, delegate, serialise."""

from __future__ import annotations

import django
from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response


@api_view(["GET"])
def health(request: Request) -> Response:
    """Liveness probe.

    Used by docker compose and Render to decide whether the container is
    ready to receive traffic, so it must not touch the database or any
    external service.
    """
    return Response(
        {
            "status": "ok",
            "django": django.get_version(),
            "routing_provider": settings.ROUTING_PROVIDER,
            "vehicle": {
                "range_miles": settings.VEHICLE_RANGE_MILES,
                "mpg": settings.VEHICLE_MPG,
            },
        },
        status=status.HTTP_200_OK,
    )
