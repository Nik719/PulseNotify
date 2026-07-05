import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..services.pricing import UnknownRouteError, get_calendar_prices, get_mock_price

logger = logging.getLogger("pulse.flights")


class FlightPriceView(APIView):
    """
    GET /api/flights/price/?route=DEL-BOM[&date=YYYY-MM-DD] — public mock price feed.

    Called internally by the check_prices Celery task via requests.get().
    An optional `date` param returns a deterministic price for that date.
    """

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        route = request.GET.get("route", "").strip().upper()
        date = request.GET.get("date", "").strip() or None
        try:
            price = get_mock_price(route, date)
        except UnknownRouteError:
            logger.info("Price requested for unknown route=%r", route)
            return Response(
                {"error": {"code": 404, "message": "Route not found.", "details": None}},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response({"route": route, "price": price, "date": date}, status=status.HTTP_200_OK)


class FlightPriceCalendarView(APIView):
    """
    GET /api/flights/price/calendar/?route=DEL-BOM[&days=30] — public.

    Returns deterministic prices for the route for the next N days (max 60).
    Marks cheapest and priciest dates so the frontend can colour-code them.
    """

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        route = request.GET.get("route", "").strip().upper()
        try:
            days = min(int(request.GET.get("days", 30)), 60)
        except (ValueError, TypeError):
            days = 30
        try:
            prices = get_calendar_prices(route, days)
        except UnknownRouteError:
            logger.info("Calendar requested for unknown route=%r", route)
            return Response(
                {"error": {"code": 404, "message": "Route not found.", "details": None}},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response({"route": route, "prices": prices}, status=status.HTTP_200_OK)
