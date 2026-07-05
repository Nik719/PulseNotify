"""
Mock price feed domain logic.

Kept out of the view so the price source can be swapped (e.g. a real
flight API) without touching HTTP handling, and so it is unit-testable.
"""
import random

MOCK_PRICES = {
    "DEL-BOM": (3000, 7000),
    "BLR-HYD": (1500, 4000),
    "DEL-BLR": (4000, 9000),
    "BOM-GOA": (2000, 5000),
}


class UnknownRouteError(Exception):
    """Raised when a route is not present in the mock price table."""


def get_mock_price(route: str) -> int:
    """Return a random price for a known route, or raise UnknownRouteError."""
    price_range = MOCK_PRICES.get(route)
    if not price_range:
        raise UnknownRouteError(route)
    return random.randint(*price_range)
