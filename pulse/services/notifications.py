"""
Notification domain logic — used by Celery tasks.

Keeping this in a service makes the behaviour (message format, idempotency,
status transition) unit-testable without going through Celery.
"""
import logging
from decimal import Decimal

from django.db import transaction

from ..models import NotificationLog, PriceAlert

logger = logging.getLogger("pulse.notifications")


def build_message(alert: PriceAlert, triggered_price) -> str:
    return (
        f"Price alert triggered! {alert.origin}-{alert.destination} "
        f"is now ₹{triggered_price} - below your threshold of "
        f"₹{alert.threshold_price}"
    )


@transaction.atomic
def record_notification(alert_id: int, triggered_price) -> NotificationLog | None:
    """
    Write a NotificationLog and mark the alert TRIGGERED, atomically.

    Idempotent: if the alert is no longer ACTIVE (already triggered by a
    concurrent worker, or deactivated by the user between the check and
    this task running), no duplicate notification is written.
    """
    try:
        alert = PriceAlert.objects.select_for_update().get(id=alert_id)
    except PriceAlert.DoesNotExist:
        logger.warning("send_notification: alert %s no longer exists", alert_id)
        return None

    if alert.status != PriceAlert.Status.ACTIVE:
        logger.info(
            "send_notification: alert %s is %s, skipping duplicate notification",
            alert_id,
            alert.status,
        )
        return None

    triggered_price = Decimal(str(triggered_price))
    log = NotificationLog.objects.create(
        alert=alert,
        triggered_price=triggered_price,
        message=build_message(alert, triggered_price),
    )
    alert.status = PriceAlert.Status.TRIGGERED
    alert.save(update_fields=["status"])
    logger.info(
        "Notification recorded: alert=%s route=%s price=%s",
        alert.id,
        alert.route,
        triggered_price,
    )
    return log
