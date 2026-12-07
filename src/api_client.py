import logging
import time

import requests

from src.config import (
    API_URL,
    REQUEST_PARAMS,
    REQUEST_TIMEOUT,
    MAX_RETRIES
)

logger = logging.getLogger(__name__)


def fetch_data():
    """
    Fetch data from API with retry mechanism.
    """

    for attempt in range(1, MAX_RETRIES + 1):

        try:
            response = requests.get(
                API_URL,
                params=REQUEST_PARAMS,
                timeout=REQUEST_TIMEOUT
            )

            response.raise_for_status()

            data = response.json()

            if not isinstance(data, list):
                raise ValueError(
                    "Expected a list of records from API"
                )

            logger.info(
                "Successfully received %s records",
                len(data)
            )

            return data

        except requests.exceptions.HTTPError as error:

            status_code = (
                error.response.status_code
                if error.response is not None
                else None
            )

            # Retry only temporary server errors
            if status_code is None or status_code < 500:
                logger.exception("HTTP request failed")
                raise

            if attempt == MAX_RETRIES:
                logger.exception("HTTP request failed after retries")
                raise

        except (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError
        ):

            if attempt == MAX_RETRIES:
                logger.exception("API connection failed")
                raise

        except ValueError:
            logger.exception("Invalid API response")
            raise

        logger.warning(
            "Request attempt %s/%s failed. Retrying...",
            attempt,
            MAX_RETRIES
        )

        time.sleep(2 ** (attempt - 1))

    raise RuntimeError("API request failed after all retries")