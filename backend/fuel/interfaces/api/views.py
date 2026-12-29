"""
HTTP entrypoints.

These stay thin on purpose: validate, build a query, hand it to the use
case, present the result. All the interesting behaviour lives in
fuel/domain and fuel/application, where it can be tested without a
request object.
"""

from __future__ import annotations

import logging
import time

import django
from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from fuel.application.plan_route import (
    PlanRouteUseCase,
    RoutePlanningError,
    RouteQuery,
)
from fuel.infrastructure.providers import get_geocoder, get_router
from fuel.infrastructure.providers.caching import CachedGeocoder, CachedRouter
from fuel.infrastructure.station_index import get_station_index
from fuel.interfaces.api import presenters
from fuel.interfaces.api.serializers import RouteRequestSerializer

logger = logging.getLogger(__name__)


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


@api_view(["POST", "GET"])
def plan_route(request: Request) -> Response:
    """Plan a route and its fuel stops.

    POST a JSON body, or GET with query parameters for quick manual checks:

        POST {"start": "Dallas, TX", "finish": "Chicago, IL"}
        GET  /api/route/?start=Dallas,+TX&finish=Chicago,+IL
    """
    started_at = time.perf_counter()

    payload = request.data if request.method == "POST" else request.query_params
    serializer = RouteRequestSerializer(data=payload)
    serializer.is_valid(raise_exception=True)

    range_miles, mpg, corridor_miles = serializer.validated_vehicle()
    start = serializer.validated_data["start"]
    finish = serializer.validated_data["finish"]

    router = CachedRouter(get_router())
    geocoder = CachedGeocoder(get_geocoder())
    use_case = PlanRouteUseCase(
        router=router, geocoder=geocoder, station_index=get_station_index()
    )

    query = RouteQuery(
        start_text=start["text"],
        finish_text=finish["text"],
        start_point=start["point"],
        finish_point=finish["point"],
        range_miles=range_miles,
        mpg=mpg,
        corridor_miles=corridor_miles,
    )

    try:
        outcome = use_case.execute(query)
    except RoutePlanningError as exc:
        logger.info("Route planning rejected: %s", exc.message)
        return Response(
            {"error": exc.message, "field": exc.field_name},
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    body = presenters.route_response(
        outcome.plan,
        geometry_format=serializer.validated_data["geometry"],
        quality=serializer.validated_data["quality"],
        range_miles=range_miles,
        mpg=mpg,
        corridor_miles=corridor_miles,
        provider=router.name,
        external_calls=outcome.external_calls,
        route_cached=outcome.route_cached,
        elapsed_ms=(time.perf_counter() - started_at) * 1000.0,
    )
    return Response(body, status=status.HTTP_200_OK)
