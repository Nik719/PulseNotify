"""Mock price feed — public access, price ranges, unknown routes."""
from django.urls import reverse
from rest_framework.test import APITestCase

from ..services.pricing import MOCK_PRICES


class FlightPriceFeedTests(APITestCase):
    url = reverse("flight-price")

    def test_no_authentication_required(self):
        res = self.client.get(self.url, {"route": "DEL-BOM"})
        self.assertEqual(res.status_code, 200)

    def test_valid_route_returns_price_within_range(self):
        low, high = MOCK_PRICES["DEL-BOM"]
        for _ in range(20):  # randomised — sample repeatedly
            res = self.client.get(self.url, {"route": "DEL-BOM"})
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.data["route"], "DEL-BOM")
            self.assertTrue(low <= res.data["price"] <= high)

    def test_route_is_case_insensitive(self):
        res = self.client.get(self.url, {"route": "del-bom"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["route"], "DEL-BOM")

    def test_unknown_route_returns_404(self):
        res = self.client.get(self.url, {"route": "XYZ-ABC"})
        self.assertEqual(res.status_code, 404)
        self.assertIn("error", res.data)

    def test_missing_route_param_returns_404(self):
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_all_seeded_routes_are_served(self):
        for route in MOCK_PRICES:
            res = self.client.get(self.url, {"route": route})
            self.assertEqual(res.status_code, 200, route)
