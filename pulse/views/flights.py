import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..services.pricing import UnknownRouteError, get_mock_price

logger = logging.getLogger("pulse.flights")


class FlightPriceView(APIView):
    """
    GET /api/flights/price/?route=DEL-BOM — public mock price feed.

    Called internally by the check_prices Celery task via requests.get().
    """

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        route = request.GET.get("route", "").strip().upper()
        try:
            price = get_mock_price(route)
        except UnknownRouteError:
            logger.info("Price requested for unknown route=%r", route)
            return Response(
                {"error": {"code": 404, "message": "Route not found.", "details": None}},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response({"route": route, "price": price}, status=status.HTTP_200_OK)
