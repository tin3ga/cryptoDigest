import unittest
from unittest.mock import MagicMock, call, patch

import requests

from crypto_digest import main
from crypto_digest.config import Settings
from crypto_digest.notifier import DeliveryError


def response_with_status(status_code, headers=None):
    response = MagicMock()
    response.status_code = status_code
    response.headers = headers or {}
    if status_code >= 400:
        response.raise_for_status.side_effect = requests.HTTPError(
            f"HTTP {status_code}", response=response
        )
    return response


class CoinMarketCapRequestTests(unittest.TestCase):
    def setUp(self):
        self.headers = {"X-CMC_PRO_API_KEY": "test-key"}
        self.params = {"start": 1, "limit": 5}

    @patch("crypto_digest.main.logger.info")
    @patch("crypto_digest.main._request_coinmarketcap")
    def test_delivery_failure_is_not_logged_as_success(self, request, log_info):
        response = MagicMock()
        response.status_code = 200
        response.json.return_value = {
            "data": [
                {
                    "name": "Bitcoin",
                    "quote": {
                        "USD": {
                            "price": 100,
                            "volume_change_24h": 1,
                            "percent_change_24h": 1,
                            "percent_change_7d": 1,
                            "percent_change_30d": 1,
                        }
                    },
                }
            ]
        }
        request.return_value = response
        manager = MagicMock()
        manager.send_email.side_effect = DeliveryError("SMTP authentication failed")
        settings = Settings(
            "api-key", "sender@example.com", "secret", "reader@example.com"
        )

        with self.assertRaises(DeliveryError):
            main.fetch_data(settings, notification_manager=manager)

        log_info.assert_not_called()

    @patch("crypto_digest.main.requests.get")
    def test_success_uses_finite_connect_and_read_timeouts(self, get):
        success = response_with_status(200)
        get.return_value = success

        result = main._request_coinmarketcap(headers=self.headers, params=self.params)

        self.assertIs(result, success)
        get.assert_called_once_with(
            url=main.URL,
            headers=self.headers,
            params=self.params,
            timeout=(5, 30),
        )

    @patch("crypto_digest.main.time.sleep")
    @patch("crypto_digest.main.requests.get")
    def test_timeout_is_retried_and_can_succeed(self, get, sleep):
        success = response_with_status(200)
        get.side_effect = [requests.Timeout("timed out"), success]

        result = main._request_coinmarketcap(headers=self.headers, params=self.params)

        self.assertIs(result, success)
        self.assertEqual(get.call_count, 2)
        sleep.assert_called_once_with(1)
        self.assertTrue(all(c.kwargs["timeout"] == (5, 30) for c in get.call_args_list))

    @patch("crypto_digest.main.time.sleep")
    @patch("crypto_digest.main.requests.get")
    def test_connection_error_is_retried_and_can_succeed(self, get, sleep):
        success = response_with_status(200)
        get.side_effect = [requests.ConnectionError("connection reset"), success]

        result = main._request_coinmarketcap(headers=self.headers, params=self.params)

        self.assertIs(result, success)
        self.assertEqual(get.call_count, 2)
        sleep.assert_called_once_with(1)

    @patch("crypto_digest.main.time.sleep")
    @patch("crypto_digest.main.requests.get")
    def test_server_error_and_rate_limit_retry_with_retry_after(self, get, sleep):
        success = response_with_status(200)
        get.side_effect = [
            response_with_status(503),
            response_with_status(429, {"Retry-After": "3"}),
            success,
        ]

        result = main._request_coinmarketcap(headers=self.headers, params=self.params)

        self.assertIs(result, success)
        self.assertEqual(sleep.call_args_list, [call(1), call(3)])
        self.assertEqual(get.call_count, 3)

    @patch("crypto_digest.main.time.sleep")
    @patch("crypto_digest.main.requests.get")
    def test_retry_after_delay_is_capped(self, get, sleep):
        get.side_effect = [
            response_with_status(429, {"Retry-After": "999"}),
            response_with_status(200),
        ]

        main._request_coinmarketcap(headers=self.headers, params=self.params)

        sleep.assert_called_once_with(main.MAX_RETRY_AFTER_SECONDS)

    @patch("crypto_digest.main.time.sleep")
    @patch("crypto_digest.main.requests.get")
    def test_permanent_client_error_is_not_retried(self, get, sleep):
        unauthorized = response_with_status(401)
        get.return_value = unauthorized

        with self.assertRaises(requests.HTTPError):
            main._request_coinmarketcap(headers=self.headers, params=self.params)

        get.assert_called_once()
        sleep.assert_not_called()

    @patch("crypto_digest.main.time.sleep")
    @patch("crypto_digest.main.requests.get")
    def test_exhausted_network_retries_raise_clear_error(self, get, sleep):
        get.side_effect = requests.Timeout("timed out")

        with self.assertRaisesRegex(
            requests.RequestException,
            rf"CoinMarketCap request failed after {main.MAX_RETRIES + 1} attempts",
        ):
            main._request_coinmarketcap(headers=self.headers, params=self.params)

        self.assertEqual(get.call_count, main.MAX_RETRIES + 1)
        self.assertEqual(sleep.call_args_list, [call(1), call(2), call(4)])

    @patch("crypto_digest.main.time.sleep")
    @patch("crypto_digest.main.requests.get")
    def test_exhausted_server_errors_raise_clear_error(self, get, sleep):
        get.return_value = response_with_status(503)

        with self.assertRaisesRegex(
            requests.RequestException,
            rf"CoinMarketCap request failed after {main.MAX_RETRIES + 1} attempts:.*503",
        ):
            main._request_coinmarketcap(headers=self.headers, params=self.params)

        self.assertEqual(get.call_count, main.MAX_RETRIES + 1)
        self.assertEqual(sleep.call_count, main.MAX_RETRIES)


if __name__ == "__main__":
    unittest.main()
