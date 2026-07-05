"""Celery tasks — price checks, notification writes, error isolation, idempotency."""
from decimal import Decimal
from unittest.mock import patch

import requests
from django.contrib.auth.models import User
from django.test import TestCase

from ..models import NotificationLog, PriceAlert
from ..tasks import check_prices, send_notification


class FakeResponse:
    def __init__(self, status_code=200, payload=None, bad_json=False):
        self.status_code = status_code
        self._payload = payload or {}
        self._bad_json = bad_json

    def json(self):
        if self._bad_json:
            raise ValueError("not json")
        return self._payload


class CheckPricesTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u", password="p")
        self.alert = PriceAlert.objects.create(
            user=self.user, origin="DEL", destination="BOM", threshold_price=4500
        )

    @patch("pulse.tasks.requests.get")
    def test_price_below_threshold_fires_notification(self, mock_get):
        mock_get.return_value = FakeResponse(200, {"route": "DEL-BOM", "price": 4200})
        result = check_prices()
        self.assertEqual(result["notifications_fired"], 1)
        self.assertEqual(NotificationLog.objects.count(), 1)  # eager mode ran it
        self.alert.refresh_from_db()
        self.assertEqual(self.alert.status, PriceAlert.Status.TRIGGERED)

    @patch("pulse.tasks.requests.get")
    def test_price_above_threshold_does_not_fire(self, mock_get):
        mock_get.return_value = FakeResponse(200, {"route": "DEL-BOM", "price": 5000})
        result = check_prices()
        self.assertEqual(result["notifications_fired"], 0)
        self.assertEqual(NotificationLog.objects.count(), 0)

    @patch("pulse.tasks.requests.get")
    def test_price_equal_to_threshold_fires(self, mock_get):
        mock_get.return_value = FakeResponse(200, {"route": "DEL-BOM", "price": 4500})
        result = check_prices()
        self.assertEqual(result["notifications_fired"], 1)

    @patch("pulse.tasks.requests.get")
    def test_inactive_and_triggered_alerts_are_skipped(self, mock_get):
        self.alert.status = PriceAlert.Status.TRIGGERED
        self.alert.save()
        PriceAlert.objects.create(
            user=self.user,
            origin="BLR",
            destination="HYD",
            threshold_price=9999,
            status=PriceAlert.Status.INACTIVE,
        )
        mock_get.return_value = FakeResponse(200, {"price": 1})
        result = check_prices()
        self.assertEqual(result["notifications_fired"], 0)
        mock_get.assert_not_called()  # no active alerts → no HTTP calls at all

    @patch("pulse.tasks.requests.get")
    def test_non_200_feed_response_is_skipped_gracefully(self, mock_get):
        mock_get.return_value = FakeResponse(404, {"error": "Route not found"})
        result = check_prices()
        self.assertEqual(result["notifications_fired"], 0)
        self.assertEqual(NotificationLog.objects.count(), 0)

    @patch("pulse.tasks.requests.get")
    def test_network_error_does_not_crash_the_run(self, mock_get):
        mock_get.side_effect = requests.ConnectionError("boom")
        result = check_prices()  # must not raise
        self.assertEqual(result["notifications_fired"], 0)

    @patch("pulse.tasks.requests.get")
    def test_malformed_feed_body_is_skipped(self, mock_get):
        mock_get.return_value = FakeResponse(200, bad_json=True)
        result = check_prices()
        self.assertEqual(result["notifications_fired"], 0)

    @patch("pulse.tasks.requests.get")
    def test_invalid_price_type_is_skipped(self, mock_get):
        mock_get.return_value = FakeResponse(200, {"price": "cheap"})
        result = check_prices()
        self.assertEqual(result["notifications_fired"], 0)

    @patch("pulse.tasks.requests.get")
    def test_one_bad_route_does_not_block_others(self, mock_get):
        PriceAlert.objects.create(
            user=self.user, origin="BLR", destination="HYD", threshold_price=4000
        )

        def side_effect(url, params=None, timeout=None):
            if params["route"] == "DEL-BOM":
                raise requests.Timeout("slow")
            return FakeResponse(200, {"price": 1500})

        mock_get.side_effect = side_effect
        result = check_prices()
        self.assertEqual(result["notifications_fired"], 1)  # BLR-HYD still fired

    @patch("pulse.tasks.requests.get")
    def test_feed_called_with_timeout(self, mock_get):
        mock_get.return_value = FakeResponse(200, {"price": 9999})
        check_prices()
        _, kwargs = mock_get.call_args
        self.assertIn("timeout", kwargs)


class SendNotificationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u", password="p")
        self.alert = PriceAlert.objects.create(
            user=self.user, origin="DEL", destination="BOM", threshold_price=4500
        )

    def test_creates_log_and_marks_alert_triggered(self):
        send_notification(self.alert.id, 4200)
        log = NotificationLog.objects.get()
        self.assertEqual(log.alert, self.alert)
        self.assertEqual(log.triggered_price, Decimal("4200"))
        self.assertIn("DEL-BOM", log.message)
        self.assertIn("4500", log.message)
        self.alert.refresh_from_db()
        self.assertEqual(self.alert.status, PriceAlert.Status.TRIGGERED)

    def test_is_idempotent_no_duplicate_notifications(self):
        send_notification(self.alert.id, 4200)
        send_notification(self.alert.id, 4100)  # alert already TRIGGERED
        self.assertEqual(NotificationLog.objects.count(), 1)

    def test_deactivated_alert_gets_no_notification(self):
        self.alert.status = PriceAlert.Status.INACTIVE
        self.alert.save()
        send_notification(self.alert.id, 4200)
        self.assertEqual(NotificationLog.objects.count(), 0)

    def test_missing_alert_handled_gracefully(self):
        result = send_notification(999999, 4200)  # must not raise
        self.assertIsNone(result)
        self.assertEqual(NotificationLog.objects.count(), 0)
