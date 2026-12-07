import pytest
import requests

from unittest.mock import Mock, patch

from src.api_client import fetch_data


@patch("src.api_client.requests.get")
def test_fetch_data_success(mock_get):
    mock_response = Mock()

    mock_response.json.return_value = [
        {
            "userId": 1,
            "id": 1,
            "title": "Test title",
            "body": "Test body"
        }
    ]

    mock_get.return_value = mock_response

    result = fetch_data()

    assert len(result) == 1
    assert result[0]["id"] == 1

    mock_response.raise_for_status.assert_called_once()


@patch("src.api_client.requests.get")
def test_fetch_data_http_error(mock_get):
    mock_get.side_effect = requests.exceptions.HTTPError(
        "HTTP Error"
    )

    with pytest.raises(requests.exceptions.HTTPError):
        fetch_data()


@patch("src.api_client.requests.get")
def test_fetch_data_invalid_response(mock_get):
    mock_response = Mock()

    mock_response.json.return_value = {
        "error": "Invalid response"
    }

    mock_get.return_value = mock_response

    with pytest.raises(ValueError):
        fetch_data()