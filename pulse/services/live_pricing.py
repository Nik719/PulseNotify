"""
Live flight prices from Google Flights, via SerpApi's Google Flights API.

https://serpapi.com/google-flights-api

SerpApi's free plan allows 250 searches/month and 50/hour, while Celery Beat
checks every route every 60 seconds. So every result is cached (in Redis, shared
by the web server and the Celery worker) for LIVE_PRICE_CACHE_SECONDS — 6 hours
by default, ~120 searches/month per route. Failures are cached briefly too, so
a broken route doesn't burn the hourly limit with one retry per minute.
"""
import logging
from datetime import date, datetime, timedelta, timezone

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger("pulse.live_pricing")

SERPAPI_URL = "https://serpapi.com/search"
SOURCE = "google_flights"


class InvalidRouteError(Exception):
    """Route isn't two 3-letter IATA airport codes, e.g. DEL-BOM."""


class PriceUnavailableError(Exception):
    """The live price couldn't be fetched (network, API error, no flights)."""


def parse_route(route: str) -> tuple[str, str]:
    parts = route.split("-")
    if len(parts) != 2 or not all(len(p) == 3 and p.isalpha() for p in parts):
        raise InvalidRouteError(route)
    origin, destination = (p.upper() for p in parts)
    if origin == destination:
        raise InvalidRouteError(route)
    return origin, destination


def resolve_outbound_date(date_str: str | None) -> str:
    """The travel date to price: the given YYYY-MM-DD, or N days from today."""
    if not date_str:
        return (date.today() + timedelta(days=settings.LIVE_PRICE_DAYS_AHEAD)).isoformat()
    try:
        d = date.fromisoformat(date_str)
    except ValueError:
        raise PriceUnavailableError("Date must be YYYY-MM-DD.")
    if d < date.today():
        raise PriceUnavailableError("Date is in the past.")
    return d.isoformat()


def get_live_price(route: str, date_str: str | None = None) -> dict:
    """
    Return {"price", "outbound_date", "fetched_at", "source"} for the cheapest
    one-way economy fare on `route`, served from cache when fresh.
    Raises InvalidRouteError or PriceUnavailableError.
    """
    origin, destination = parse_route(route)
    outbound_date = resolve_outbound_date(date_str)
    key = f"live_price:{origin}-{destination}:{outbound_date}"

    cached = cache.get(key)
    if cached is not None:
        if "error" in cached:
            raise PriceUnavailableError(cached["error"])
        return cached

    try:
        result = _fetch_from_serpapi(origin, destination, outbound_date)
    except PriceUnavailableError as exc:
        cache.set(key, {"error": str(exc)}, settings.LIVE_PRICE_ERROR_CACHE_SECONDS)
        raise
    cache.set(key, result, settings.LIVE_PRICE_CACHE_SECONDS)
    return result


def _fetch_from_serpapi(origin: str, destination: str, outbound_date: str) -> dict:
    if not settings.SERPAPI_API_KEY:
        raise PriceUnavailableError("Live prices are not configured (SERPAPI_API_KEY is empty).")

    params = {
        "engine": "google_flights",
        "departure_id": origin,
        "arrival_id": destination,
        "outbound_date": outbound_date,
        "type": "2",  # one way
        "currency": "INR",
        "hl": "en",
        "gl": "in",
        "api_key": settings.SERPAPI_API_KEY,
    }
    route = f"{origin}-{destination}"
    try:
        response = requests.get(SERPAPI_URL, params=params, timeout=settings.SERPAPI_TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        # Log the exception type only: its text can contain the full URL, API key included.
        logger.error("SerpApi unreachable for route=%s: %s", route, type(exc).__name__)
        raise PriceUnavailableError("Couldn't reach the live price service.")

    try:
        data = response.json()
    except ValueError:
        logger.error("SerpApi returned non-JSON (HTTP %s) for route=%s", response.status_code, route)
        raise PriceUnavailableError("The live price service returned an invalid response.")

    if not isinstance(data, dict):
        raise PriceUnavailableError("The live price service returned an invalid response.")
    if data.get("error") or response.status_code != 200:
        message = str(data.get("error") or f"HTTP {response.status_code}")
        logger.warning("SerpApi error for route=%s date=%s: %s", route, outbound_date, message)
        raise PriceUnavailableError(f"Live price service error: {message}")

    price = _lowest_price(data)
    if price is None:
        raise PriceUnavailableError(f"No flights found for {route} on {outbound_date}.")

    logger.info("Live price route=%s date=%s price=%s", route, outbound_date, price)
    return {
        "price": price,
        "outbound_date": outbound_date,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source": SOURCE,
    }


def _lowest_price(data: dict):
    insights = data.get("price_insights") or {}
    lowest = insights.get("lowest_price")
    if isinstance(lowest, (int, float)) and lowest > 0:
        return lowest
    prices = [
        f.get("price")
        for f in (data.get("best_flights") or []) + (data.get("other_flights") or [])
        if isinstance(f, dict)
    ]
    prices = [p for p in prices if isinstance(p, (int, float)) and p > 0]
    return min(prices) if prices else None
