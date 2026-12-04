import logging
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import List

import requests
from pydantic import BaseModel

from .config import Settings
from .email_template import build_subject, render_digest
from .notifier import DeliveryError, NotificationManager

URL = "https://pro-api.coinmarketcap.com/v1/cryptocurrency/listings/latest"

# Four total attempts (the initial request plus three retries). Fallback waits
# are 1, 2, and 4 seconds; server-provided Retry-After waits are honored up to
# 30 seconds so a malformed or excessive header cannot stall the workflow.
REQUEST_TIMEOUT = (5, 30)
MAX_RETRIES = 3
BACKOFF_BASE_SECONDS = 1
MAX_RETRY_AFTER_SECONDS = 30

# implement custom logger
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)
handler = logging.FileHandler("event.log")
formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")

handler.setFormatter(formatter)
logger.addHandler(handler)


# model response data
class CoinData(BaseModel):
    coin_name: str
    coin_price: float
    volume_change_24h: float
    percentage_change_24h: float
    percentage_change_7d: float
    percentage_change_30d: float


class CoinDataResponse(BaseModel):
    coins: List[CoinData]


def _retry_after_seconds(response: requests.Response) -> float | None:
    """Return a bounded Retry-After delay, supporting seconds and HTTP dates."""
    value = response.headers.get("Retry-After")
    if not value:
        return None

    try:
        delay = max(0.0, float(value))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            delay = max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None

    return min(delay, MAX_RETRY_AFTER_SECONDS)


def _request_coinmarketcap(*, headers: dict, params: dict) -> requests.Response:
    """Make a timed CoinMarketCap request with bounded transient retries."""
    last_error: requests.RequestException | None = None

    for attempt in range(MAX_RETRIES + 1):
        try:
            response = requests.get(
                url=URL,
                headers=headers,
                params=params,
                timeout=REQUEST_TIMEOUT,
            )
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_error = exc
            retry_after = None
        else:
            if response.status_code != 429 and not 500 <= response.status_code <= 599:
                response.raise_for_status()
                return response

            last_error = requests.HTTPError(
                f"CoinMarketCap returned HTTP {response.status_code}",
                response=response,
            )
            retry_after = (
                _retry_after_seconds(response) if response.status_code == 429 else None
            )

        if attempt == MAX_RETRIES:
            break

        delay = retry_after
        if delay is None:
            delay = min(
                BACKOFF_BASE_SECONDS * (2**attempt),
                MAX_RETRY_AFTER_SECONDS,
            )
        time.sleep(delay)

    raise requests.RequestException(
        f"CoinMarketCap request failed after {MAX_RETRIES + 1} attempts: {last_error}"
    ) from last_error


def fetch_data(
    settings: Settings, notification_manager: NotificationManager | None = None
):
    # fetch data from api
    header = {"X-CMC_PRO_API_KEY": settings.api_key}
    query = {"start": 1, "limit": 5}

    response = _request_coinmarketcap(headers=header, params=query)
    if response.status_code == 200:
        data = response.json()

        coin_data_response = CoinDataResponse(
            coins=[
                CoinData(
                    coin_name=coin["name"],
                    coin_price=coin["quote"]["USD"]["price"],
                    volume_change_24h=coin["quote"]["USD"]["volume_change_24h"],
                    percentage_change_24h=coin["quote"]["USD"]["percent_change_24h"],
                    percentage_change_7d=coin["quote"]["USD"]["percent_change_7d"],
                    percentage_change_30d=coin["quote"]["USD"]["percent_change_30d"],
                )
                for coin in data["data"]
            ]
        )

        # send email and log event
        generated_at = datetime.now(timezone.utc)
        digest = render_digest(coin_data_response.coins, generated_at=generated_at)
        notification_manager = notification_manager or NotificationManager(
            app_email=settings.app_email,
            app_pass=settings.app_pass,
            personal_email=settings.personal_email,
            smtp_host=settings.smtp_host,
            smtp_port=settings.smtp_port,
            smtp_timeout=settings.smtp_timeout,
        )
        if notification_manager.send_email(
            subject=build_subject(generated_at),
            text_body=digest.text_body,
            html_body=digest.html_body,
        ):
            logger.info("email sent successfully")


def run(settings: Settings):
    """Fetch, render, and deliver a digest using validated settings."""
    return fetch_data(settings)


if __name__ == "__main__":
    from .config import ConfigurationError

    try:
        run(Settings.from_env())
    except ConfigurationError as exc:
        logger.error("Configuration error: %s", exc)
        raise SystemExit(1) from None
    except DeliveryError as exc:
        logger.error("Email delivery error: %s", exc)
        raise SystemExit(1) from None
