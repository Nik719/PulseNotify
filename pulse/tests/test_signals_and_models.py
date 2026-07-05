"""Signals and model behaviour."""
from django.contrib.auth.models import User
from django.test import TestCase

from ..models import PriceAlert, UserProfile


class UserProfileSignalTests(TestCase):
    def test_profile_auto_created_on_user_creation(self):
        user = User.objects.create_user(username="newbie", password="pass123")
        self.assertTrue(UserProfile.objects.filter(user=user).exists())

    def test_default_role_is_user(self):
        user = User.objects.create_user(username="newbie", password="pass123")
        self.assertEqual(user.profile.role, UserProfile.Role.USER)

    def test_saving_existing_user_does_not_duplicate_profile(self):
        user = User.objects.create_user(username="newbie", password="pass123")
        user.email = "n@example.com"
        user.save()
        self.assertEqual(UserProfile.objects.filter(user=user).count(), 1)


class PriceAlertModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="u", password="p")

    def test_route_property(self):
        alert = PriceAlert.objects.create(
            user=self.user, origin="DEL", destination="BOM", threshold_price=4500
        )
        self.assertEqual(alert.route, "DEL-BOM")

    def test_str_contains_route_and_threshold(self):
        alert = PriceAlert.objects.create(
            user=self.user, origin="DEL", destination="BOM", threshold_price=4500
        )
        self.assertIn("DEL-BOM", str(alert))

    def test_default_status_is_active(self):
        alert = PriceAlert.objects.create(
            user=self.user, origin="DEL", destination="BOM", threshold_price=4500
        )
        self.assertEqual(alert.status, PriceAlert.Status.ACTIVE)
