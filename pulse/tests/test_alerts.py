"""Alert endpoints — authorization, ownership scoping, validation, soft delete."""
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APITestCase

from ..models import PriceAlert


class AlertAPITestBase(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user(username="alice", password="pass123")
        self.bob = User.objects.create_user(username="bob", password="pass123")

    def auth_as(self, user):
        self.client.force_authenticate(user=user)


class CreateAlertTests(AlertAPITestBase):
    url = reverse("alerts")

    def test_unauthenticated_create_returns_401(self):
        res = self.client.post(
            self.url, {"origin": "DEL", "destination": "BOM", "threshold_price": 4500}
        )
        self.assertEqual(res.status_code, 401)

    def test_create_returns_201_and_owner_is_request_user(self):
        self.auth_as(self.alice)
        res = self.client.post(
            self.url, {"origin": "DEL", "destination": "BOM", "threshold_price": 4500}
        )
        self.assertEqual(res.status_code, 201)
        alert = PriceAlert.objects.get(id=res.data["id"])
        self.assertEqual(alert.user, self.alice)
        self.assertEqual(alert.status, PriceAlert.Status.ACTIVE)

    def test_user_id_in_body_is_ignored(self):
        self.auth_as(self.alice)
        res = self.client.post(
            self.url,
            {
                "origin": "DEL",
                "destination": "BOM",
                "threshold_price": 4500,
                "user": self.bob.id,
                "user_id": self.bob.id,
            },
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(PriceAlert.objects.get(id=res.data["id"]).user, self.alice)

    def test_status_in_body_is_ignored(self):
        self.auth_as(self.alice)
        res = self.client.post(
            self.url,
            {"origin": "DEL", "destination": "BOM", "threshold_price": 4500,
             "status": "triggered"},
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["status"], "active")

    def test_origin_and_destination_are_normalised_to_uppercase(self):
        self.auth_as(self.alice)
        res = self.client.post(
            self.url, {"origin": " del ", "destination": "bom", "threshold_price": 4500}
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["origin"], "DEL")
        self.assertEqual(res.data["destination"], "BOM")

    def test_invalid_payloads_return_400(self):
        self.auth_as(self.alice)
        bad_payloads = [
            {},
            {"origin": "DEL"},  # missing fields
            {"origin": "DEL", "destination": "BOM", "threshold_price": -100},
            {"origin": "DEL", "destination": "BOM", "threshold_price": 0},
            {"origin": "DEL", "destination": "BOM", "threshold_price": "abc"},
            {"origin": "D3L", "destination": "BOM", "threshold_price": 4500},
            {"origin": "X", "destination": "BOM", "threshold_price": 4500},
            {"origin": "DEL", "destination": "DEL", "threshold_price": 4500},
        ]
        for payload in bad_payloads:
            res = self.client.post(self.url, payload)
            self.assertEqual(res.status_code, 400, payload)
            self.assertIn("error", res.data)


class ListAlertTests(AlertAPITestBase):
    url = reverse("alerts")

    def test_unauthenticated_list_returns_401(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_list_is_scoped_to_request_user(self):
        PriceAlert.objects.create(
            user=self.alice, origin="DEL", destination="BOM", threshold_price=4500
        )
        PriceAlert.objects.create(
            user=self.bob, origin="BLR", destination="HYD", threshold_price=2000
        )
        self.auth_as(self.alice)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data), 1)
        self.assertEqual(res.data[0]["origin"], "DEL")

    def test_empty_list_returns_200_not_404(self):
        self.auth_as(self.alice)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data, [])


class DeactivateAlertTests(AlertAPITestBase):
    def _url(self, alert_id):
        return reverse("alert-deactivate", args=[alert_id])

    def setUp(self):
        super().setUp()
        self.alert = PriceAlert.objects.create(
            user=self.alice, origin="DEL", destination="BOM", threshold_price=4500
        )

    def test_owner_can_deactivate_returns_200_inactive(self):
        self.auth_as(self.alice)
        res = self.client.delete(self._url(self.alert.id))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data, {"status": "inactive"})
        self.alert.refresh_from_db()
        self.assertEqual(self.alert.status, PriceAlert.Status.INACTIVE)

    def test_row_is_not_deleted(self):
        self.auth_as(self.alice)
        self.client.delete(self._url(self.alert.id))
        self.assertTrue(PriceAlert.objects.filter(id=self.alert.id).exists())

    def test_other_users_alert_returns_404_not_403(self):
        """Never reveal that another user's alert exists."""
        self.auth_as(self.bob)
        res = self.client.delete(self._url(self.alert.id))
        self.assertEqual(res.status_code, 404)
        self.alert.refresh_from_db()
        self.assertEqual(self.alert.status, PriceAlert.Status.ACTIVE)

    def test_nonexistent_alert_returns_404(self):
        self.auth_as(self.alice)
        self.assertEqual(self.client.delete(self._url(999999)).status_code, 404)

    def test_unauthenticated_returns_401(self):
        self.assertEqual(self.client.delete(self._url(self.alert.id)).status_code, 401)


class MyNotificationsTests(AlertAPITestBase):
    url = reverse("my-notifications")

    def test_notifications_scoped_to_own_alerts(self):
        from ..models import NotificationLog

        alice_alert = PriceAlert.objects.create(
            user=self.alice, origin="DEL", destination="BOM", threshold_price=4500
        )
        bob_alert = PriceAlert.objects.create(
            user=self.bob, origin="BLR", destination="HYD", threshold_price=2000
        )
        NotificationLog.objects.create(alert=alice_alert, triggered_price=4200, message="a")
        NotificationLog.objects.create(alert=bob_alert, triggered_price=1800, message="b")

        self.auth_as(self.alice)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data), 1)
        self.assertEqual(res.data[0]["route"], "DEL-BOM")
