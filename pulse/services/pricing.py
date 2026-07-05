"""
Mock price feed domain logic.

Kept out of the view so the price source can be swapped (e.g. a real
flight API) without touching HTTP handling, and so it is unit-testable.
"""
import hashlib
import random

MOCK_PRICES = {
    "DEL-BOM": (3000, 7000),
    "BLR-HYD": (1500, 4000),
    "DEL-BLR": (4000, 9000),
    "BOM-GOA": (2000, 5000),
    "BLR-DEL": (4000, 9000),
    "BOM-DEL": (3500, 8000),
    "HYD-BOM": (2500, 6000),
    "GOA-BOM": (2000, 5000),
}


class UnknownRouteError(Exception):
    """Raised when a route is not present in the mock price table."""


def get_mock_price(route: str, date: str = None) -> int:
    """Return a price for a known route, or raise UnknownRouteError.

    With a date string (YYYY-MM-DD) the price is deterministic for that
    route+date pair — same inputs always return the same price.
    Without a date, returns a fresh random price (live feed behaviour).
    """
    price_range = MOCK_PRICES.get(route)
    if not price_range:
        raise UnknownRouteError(route)
    if date:
        seed = int(hashlib.md5(f"{route}-{date}".encode()).hexdigest(), 16)
        rng = random.Random(seed)
        return rng.randint(*price_range)
    return random.randint(*price_range)


def get_calendar_prices(route: str, days: int = 30) -> list[dict]:
    """Return deterministic prices for `route` for the next `days` days."""
    from datetime import date, timedelta
    price_range = MOCK_PRICES.get(route)
    if not price_range:
        raise UnknownRouteError(route)
    today = date.today()
    entries = []
    for i in range(days):
        d = today + timedelta(days=i)
        date_str = d.isoformat()
        price = get_mock_price(route, date_str)
        entries.append({
            "date": date_str,
            "day": d.strftime("%a"),
            "price": price,
        })
    min_price = min(e["price"] for e in entries)
    max_price = max(e["price"] for e in entries)
    for e in entries:
        e["cheapest"] = e["price"] == min_price
        e["priciest"] = e["price"] == max_price
    return entries
