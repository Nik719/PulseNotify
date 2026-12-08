import logging

from django.conf import settings
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..services.live_pricing import InvalidRouteError, PriceUnavailableError, get_live_price
from ..services.pricing import UnknownRouteError, get_calendar_prices, get_mock_price

logger = logging.getLogger("pulse.flights")


class FlightPriceView(APIView):
    """
    GET /api/flights/price/?route=DEL-BOM[&date=YYYY-MM-DD] — public price feed.

    Called internally by the check_prices Celery task via requests.get().

    With PRICE_PROVIDER=serpapi the price is the cheapest live one-way fare on
    Google Flights (cached; see services/live_pricing.py) for `date`, or for
    LIVE_PRICE_DAYS_AHEAD days from today. Otherwise it is a mock price, and an
    optional `date` makes it deterministic. `source` says which one it is.
    """

    authentication_classes = []
    permission_classes = []

    def get(self, request):
        route = request.GET.get("route", "").strip().upper()
        date = request.GET.get("date", "").strip() or None
        if settings.PRICE_PROVIDER == "serpapi":
            return self._live(route, date)
        try:
            price = get_mock_price(route, date)
        except UnknownRouteError:
            logger.info("Price requested for unknown route=%r", route)
            return _error(404, "Route not found.")
        return Response(
            {"route": route, "price": price, "date": date, "source": "mock", "fetched_at": None},
            status=status.HTTP_200_OK,
        )

    def _live(self, route, date):
        try:
            result = get_live_price(route, date)
        except InvalidRouteError:
            logger.info("Live price requested for invalid route=%r", route)
            return _error(404, "Route not found. Use two 3-letter airport codes, e.g. DEL-BOM.")
        except PriceUnavailableError as exc:
            return _error(503, str(exc))
        return Response(
            {
                "route": route,
                "price": result["price"],
                "date": result["outbound_date"],
                "source": result["source"],
                "fetched_at": result["fetched_at"],
            },
            status=status.HTTP_200_OK,
        )


def _error(code, message):
    return Response({"error": {"code": code, "message": message, "details": None}}, status=code)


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
            return _error(404, "Route not found.")
        # The calendar is always simulated: 30 live searches per view would
        # exhaust SerpApi's free quota almost immediately.
        return Response({"route": route, "prices": prices, "source": "mock"}, status=status.HTTP_200_OK)
