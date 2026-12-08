"""Live Google Flights prices via SerpApi — parsing, caching, errors, endpoint."""
from datetime import date, timedelta
from unittest.mock import patch

import requests
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from ..services.live_pricing import (
    InvalidRouteError,
    PriceUnavailableError,
    get_live_price,
)

LIVE = override_settings(PRICE_PROVIDER="serpapi", SERPAPI_API_KEY="test-key")


class FakeResponse:
    def __init__(self, status_code=200, payload=None, json_error=False):
        self.status_code = status_code
        self._payload = payload
        self._json_error = json_error

    def json(self):
        if self._json_error:
            raise ValueError("not json")
        return self._payload


def tomorrow():
    return (date.today() + timedelta(days=1)).isoformat()


@LIVE
@patch("pulse.services.live_pricing.requests.get")
class GetLivePriceTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_uses_price_insights_lowest_price(self, mock_get):
        mock_get.return_value = FakeResponse(200, {
            "price_insights": {"lowest_price": 4321},
            "best_flights": [{"price": 5000}],
        })
        result = get_live_price("DEL-BOM")
        self.assertEqual(result["price"], 4321)
        self.assertEqual(result["source"], "google_flights")
        self.assertEqual(result["outbound_date"], tomorrow())

    def test_falls_back_to_cheapest_listed_flight(self, mock_get):
        mock_get.return_value = FakeResponse(200, {
            "best_flights": [{"price": 5200}, {"price": 4800}],
            "other_flights": [{"price": 3900}, {"no_price": True}],
        })
        self.assertEqual(get_live_price("DEL-BOM")["price"], 3900)

    def test_sends_one_way_inr_search(self, mock_get):
        mock_get.return_value = FakeResponse(200, {"price_insights": {"lowest_price": 1}})
        get_live_price("del-bom")
        _, kwargs = mock_get.call_args
        params = kwargs["params"]
        self.assertEqual(params["engine"], "google_flights")
        self.assertEqual((params["departure_id"], params["arrival_id"]), ("DEL", "BOM"))
        self.assertEqual(params["type"], "2")
        self.assertEqual(params["currency"], "INR")
        self.assertEqual(params["outbound_date"], tomorrow())
        self.assertIn("timeout", kwargs)

    def test_explicit_date_is_used(self, mock_get):
        mock_get.return_value = FakeResponse(200, {"price_insights": {"lowest_price": 1}})
        day = (date.today() + timedelta(days=10)).isoformat()
        self.assertEqual(get_live_price("DEL-BOM", day)["outbound_date"], day)

    def test_past_or_malformed_date_rejected_without_api_call(self, mock_get):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        for bad in (yesterday, "2026-13-45", "tomorrow"):
            with self.assertRaises(PriceUnavailableError):
                get_live_price("DEL-BOM", bad)
        mock_get.assert_not_called()

    def test_result_is_cached(self, mock_get):
        mock_get.return_value = FakeResponse(200, {"price_insights": {"lowest_price": 4321}})
        first = get_live_price("DEL-BOM")
        second = get_live_price("DEL-BOM")
        self.assertEqual(first, second)
        self.assertEqual(mock_get.call_count, 1)

    def test_errors_are_cached_briefly_too(self, mock_get):
        mock_get.side_effect = requests.ConnectionError("down")
        for _ in range(3):
            with self.assertRaises(PriceUnavailableError):
                get_live_price("DEL-BOM")
        self.assertEqual(mock_get.call_count, 1)

    def test_api_error_key(self, mock_get):
        mock_get.return_value = FakeResponse(401, {"error": "Invalid API key."})
        with self.assertRaisesMessage(PriceUnavailableError, "Invalid API key."):
            get_live_price("DEL-BOM")

    def test_non_200_without_error_key(self, mock_get):
        mock_get.return_value = FakeResponse(500, {})
        with self.assertRaises(PriceUnavailableError):
            get_live_price("DEL-BOM")

    def test_non_json_body(self, mock_get):
        mock_get.return_value = FakeResponse(200, json_error=True)
        with self.assertRaises(PriceUnavailableError):
            get_live_price("DEL-BOM")

    def test_no_flights(self, mock_get):
        mock_get.return_value = FakeResponse(200, {"best_flights": [], "other_flights": []})
        with self.assertRaisesMessage(PriceUnavailableError, "No flights found"):
            get_live_price("DEL-BOM")

    def test_invalid_routes_rejected_without_api_call(self, mock_get):
        for bad in ("", "DEL", "DELHI-BOM", "DEL-BOM-GOA", "D3L-BOM", "DEL-DEL"):
            with self.assertRaises(InvalidRouteError, msg=bad):
                get_live_price(bad)
        mock_get.assert_not_called()

    @override_settings(SERPAPI_API_KEY="")
    def test_missing_api_key(self, mock_get):
        with self.assertRaisesMessage(PriceUnavailableError, "SERPAPI_API_KEY"):
            get_live_price("DEL-BOM")
        mock_get.assert_not_called()


@LIVE
@patch("pulse.services.live_pricing.requests.get")
class LivePriceEndpointTests(APITestCase):
    url = reverse("flight-price")

    def setUp(self):
        cache.clear()

    def test_returns_live_price_with_source(self, mock_get):
        mock_get.return_value = FakeResponse(200, {"price_insights": {"lowest_price": 4321}})
        res = self.client.get(self.url, {"route": "del-bom"})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["route"], "DEL-BOM")
        self.assertEqual(res.data["price"], 4321)
        self.assertEqual(res.data["source"], "google_flights")
        self.assertEqual(res.data["date"], tomorrow())
        self.assertIsNotNone(res.data["fetched_at"])

    def test_any_valid_route_works_not_just_mock_routes(self, mock_get):
        mock_get.return_value = FakeResponse(200, {"price_insights": {"lowest_price": 6100}})
        self.assertEqual(self.client.get(self.url, {"route": "CCU-MAA"}).status_code, 200)

    def test_invalid_route_is_404(self, mock_get):
        res = self.client.get(self.url, {"route": "NOPE"})
        self.assertEqual(res.status_code, 404)
        self.assertIn("error", res.data)

    def test_unavailable_price_is_503_and_hides_api_key(self, mock_get):
        mock_get.side_effect = requests.ConnectionError("https://serpapi.com/search?api_key=test-key")
        res = self.client.get(self.url, {"route": "DEL-BOM"})
        self.assertEqual(res.status_code, 503)
        self.assertEqual(res.data["error"]["code"], 503)
        self.assertNotIn("test-key", str(res.data))


class MockProviderTests(APITestCase):
    def test_mock_provider_labels_source(self):
        res = self.client.get(reverse("flight-price"), {"route": "DEL-BOM"})
        self.assertEqual(res.data["source"], "mock")
