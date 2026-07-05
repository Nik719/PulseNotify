"""Admin reporting — role enforcement and aggregate correctness."""
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APITestCase

from ..models import NotificationLog, PriceAlert, UserProfile


class AdminSummaryTests(APITestCase):
    url = reverse("admin-summary")

    def setUp(self):
        self.admin = User.objects.create_user(username="admin", password="pass123")
        self.admin.profile.role = UserProfile.Role.ADMIN
        self.admin.profile.save()
        self.user = User.objects.create_user(username="regular", password="pass123")

    def test_unauthenticated_returns_401(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_regular_user_returns_403(self):
        self.client.force_authenticate(user=self.user)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 403)
        self.assertIn("error", res.data)

    def test_admin_gets_200_with_all_keys(self):
        self.client.force_authenticate(user=self.admin)
        res = self.client.get(self.url)
        self.assertEqual(res.status_code, 200)
        for key in (
            "total_alerts",
            "active_alerts",
            "triggered_alerts",
            "total_notifications",
            "top_routes",
        ):
            self.assertIn(key, res.data)

    def test_aggregates_are_correct(self):
        a1 = PriceAlert.objects.create(
            user=self.user, origin="DEL", destination="BOM", threshold_price=4500
        )
        PriceAlert.objects.create(
            user=self.user, origin="DEL", destination="BOM", threshold_price=4000
        )
        PriceAlert.objects.create(
            user=self.user,
            origin="BLR",
            destination="HYD",
            threshold_price=2000,
            status=PriceAlert.Status.TRIGGERED,
        )
        PriceAlert.objects.create(
            user=self.user,
            origin="BOM",
            destination="GOA",
            threshold_price=3000,
            status=PriceAlert.Status.INACTIVE,
        )
        NotificationLog.objects.create(alert=a1, triggered_price=4200, message="m")

        self.client.force_authenticate(user=self.admin)
        data = self.client.get(self.url).data
        self.assertEqual(data["total_alerts"], 4)
        self.assertEqual(data["active_alerts"], 2)
        self.assertEqual(data["triggered_alerts"], 1)
        self.assertEqual(data["total_notifications"], 1)

    def test_top_routes_ordered_by_alert_count(self):
        for _ in range(3):
            PriceAlert.objects.create(
                user=self.user, origin="DEL", destination="BOM", threshold_price=4500
            )
        PriceAlert.objects.create(
            user=self.user, origin="BLR", destination="HYD", threshold_price=2000
        )
        self.client.force_authenticate(user=self.admin)
        top = self.client.get(self.url).data["top_routes"]
        self.assertEqual(top[0], {"route": "DEL-BOM", "alert_count": 3})
        self.assertEqual(top[1], {"route": "BLR-HYD", "alert_count": 1})

    def test_empty_platform_returns_zeroes(self):
        self.client.force_authenticate(user=self.admin)
        data = self.client.get(self.url).data
        self.assertEqual(data["total_alerts"], 0)
        self.assertEqual(data["top_routes"], [])
