"""
Celery tasks — the engine of PulseNotify.

check_prices     — scheduled by Celery Beat every 60s. Fetches the current
                   price for every route with active alerts by calling our
                   own mock price feed over HTTP (backend-to-backend), then
                   fires send_notification.delay() for every alert whose
                   threshold is met. Never blocks on notification writing.

send_notification — async. Writes a NotificationLog and marks the alert
                    TRIGGERED (idempotently, via the notifications service).
"""
import logging

import requests
from celery import shared_task
from django.conf import settings

from .models import PriceAlert
from .services.notifications import record_notification

logger = logging.getLogger("pulse.tasks")


@shared_task
def check_prices():
    """Check current prices for all active alerts; fire notifications on hits."""
    active_alerts = PriceAlert.objects.filter(status=PriceAlert.Status.ACTIVE)
    routes = active_alerts.values_list("origin", "destination").distinct()

    checked, fired = 0, 0
    for origin, destination in routes:
        route = f"{origin}-{destination}"
        current_price = _fetch_price(route)
        if current_price is None:
            continue  # feed error already logged; skip this route, not the whole run
        checked += 1

        route_alerts = active_alerts.filter(origin=origin, destination=destination)
        for alert in route_alerts:
            if current_price <= float(alert.threshold_price):
                # Async fire-and-forget — Beat never waits on notification writes.
                send_notification.delay(alert.id, current_price)
                fired += 1

    logger.info("check_prices done: routes_checked=%s notifications_fired=%s", checked, fired)
    return {"routes_checked": checked, "notifications_fired": fired}


@shared_task
def send_notification(alert_id, triggered_price):
    """Write the NotificationLog entry and mark the alert TRIGGERED."""
    log = record_notification(alert_id, triggered_price)
    return log.id if log else None


def _fetch_price(route: str):
    """
    Call our own mock price feed. Returns a numeric price or None on any
    failure (non-200, network error, malformed body) — errors are isolated
    per route so one bad route never kills the whole scheduled run.
    """
    url = f"{settings.PRICE_FEED_BASE_URL}/api/flights/price/"
    try:
        response = requests.get(
            url,
            params={"route": route},
            timeout=settings.PRICE_FEED_TIMEOUT_SECONDS,
        )
    except requests.RequestException as exc:
        logger.error("Price feed unreachable for route=%s: %s", route, exc)
        return None

    if response.status_code != 200:
        logger.warning("Price feed returned %s for route=%s", response.status_code, route)
        return None

    try:
        price = response.json().get("price")
    except ValueError:
        logger.error("Price feed returned non-JSON body for route=%s", route)
        return None

    if not isinstance(price, (int, float)):
        logger.error("Price feed returned invalid price=%r for route=%s", price, route)
        return None
    return price
