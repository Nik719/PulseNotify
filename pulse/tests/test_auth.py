"""Authentication flows — register, login, role assignment, error shapes."""
from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework.test import APITestCase

from ..models import UserProfile


class RegisterTests(APITestCase):
    url = reverse("register")

    def test_register_returns_201_with_token_and_role(self):
        res = self.client.post(
            self.url,
            {"username": "alice", "password": "securepass", "email": "alice@example.com"},
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["username"], "alice")
        self.assertEqual(res.data["role"], "user")
        self.assertTrue(res.data["access"])

    def test_register_auto_creates_profile_with_user_role(self):
        self.client.post(self.url, {"username": "bob", "password": "securepass"})
        profile = User.objects.get(username="bob").profile
        self.assertEqual(profile.role, UserProfile.Role.USER)

    def test_duplicate_username_returns_400(self):
        User.objects.create_user(username="alice", password="x")
        res = self.client.post(self.url, {"username": "alice", "password": "securepass"})
        self.assertEqual(res.status_code, 400)
        self.assertIn("error", res.data)

    def test_duplicate_username_is_case_insensitive(self):
        User.objects.create_user(username="alice", password="x")
        res = self.client.post(self.url, {"username": "ALICE", "password": "securepass"})
        self.assertEqual(res.status_code, 400)

    def test_role_from_request_body_is_ignored(self):
        res = self.client.post(
            self.url,
            {"username": "mallory", "password": "securepass", "role": "admin"},
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["role"], "user")
        self.assertEqual(
            User.objects.get(username="mallory").profile.role, UserProfile.Role.USER
        )

    def test_missing_fields_return_400(self):
        for payload in ({}, {"username": "x"}, {"password": "securepass"}):
            res = self.client.post(self.url, payload)
            self.assertEqual(res.status_code, 400, payload)

    def test_short_password_returns_400(self):
        res = self.client.post(self.url, {"username": "carol", "password": "abc"})
        self.assertEqual(res.status_code, 400)

    def test_password_not_stored_in_plaintext(self):
        self.client.post(self.url, {"username": "dave", "password": "securepass"})
        user = User.objects.get(username="dave")
        self.assertNotEqual(user.password, "securepass")
        self.assertTrue(user.check_password("securepass"))


class LoginTests(APITestCase):
    url = reverse("login")

    def setUp(self):
        User.objects.create_user(username="alice", password="securepass")

    def test_valid_credentials_return_200_with_token(self):
        res = self.client.post(self.url, {"username": "alice", "password": "securepass"})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.data["access"])
        self.assertEqual(res.data["role"], "user")

    def test_wrong_password_returns_401(self):
        res = self.client.post(self.url, {"username": "alice", "password": "wrong"})
        self.assertEqual(res.status_code, 401)
        self.assertIn("error", res.data)

    def test_unknown_user_returns_401(self):
        res = self.client.post(self.url, {"username": "ghost", "password": "whatever"})
        self.assertEqual(res.status_code, 401)

    def test_missing_fields_return_400(self):
        res = self.client.post(self.url, {"username": "alice"})
        self.assertEqual(res.status_code, 400)

    def test_token_grants_access_to_protected_endpoint(self):
        token = self.client.post(
            self.url, {"username": "alice", "password": "securepass"}
        ).data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        res = self.client.get(reverse("alerts"))
        self.assertEqual(res.status_code, 200)
