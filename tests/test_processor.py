import pytest

from src.processor import process_data


def test_process_data_success():
    data = [
        {
            "userId": 1,
            "id": 1,
            "title": "First",
            "body": "Body 1"
        },
        {
            "userId": 2,
            "id": 2,
            "title": "Second",
            "body": "Body 2"
        }
    ]

    df, stats = process_data(data)

    assert len(df) == 2
    assert list(df.columns) == [
        "id",
        "userId",
        "title",
        "body"
    ]

    assert stats["records_received"] == 2
    assert stats["records_processed"] == 2
    assert stats["duplicates_removed"] == 0
    assert stats["missing_values"] == 0


def test_process_data_removes_duplicates():
    data = [
        {
            "userId": 1,
            "id": 1,
            "title": "First",
            "body": "Body 1"
        },
        {
            "userId": 1,
            "id": 1,
            "title": "First duplicate",
            "body": "Body duplicate"
        }
    ]

    df, stats = process_data(data)

    assert len(df) == 1
    assert stats["duplicates_removed"] == 1


def test_process_data_missing_values():
    data = [
        {
            "userId": 1,
            "id": 1,
            "title": None,
            "body": "Body"
        }
    ]

    df, stats = process_data(data)

    assert stats["missing_values"] == 1
    assert stats["missing_by_column"]["title"] == 1


def test_process_data_empty_input():
    with pytest.raises(ValueError):
        process_data([])