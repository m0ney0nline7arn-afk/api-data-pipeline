import logging

import pandas as pd

from src.config import SELECTED_FIELDS


logger = logging.getLogger(__name__)


def process_data(data):
    """
    Extract, clean and process API data.
    """

    if not data:
        raise ValueError("No data received")

    # Convert JSON records into DataFrame
    df = pd.DataFrame(data)

    # Keep only selected fields
    df = df.reindex(columns=SELECTED_FIELDS)

    # Count missing values
    missing_values = int(df.isna().sum().sum())

    missing_by_column = {
        column: int(count)
        for column, count in df.isna().sum().items()
        if count > 0
    }

    # Remove duplicate records
    records_before = len(df)

    df = df.drop_duplicates(
        subset=["id"],
        keep="first"
    )

    duplicates_removed = records_before - len(df)

    # Generate processing statistics
    stats = {
        "records_received": len(data),
        "records_processed": len(df),
        "duplicates_removed": duplicates_removed,
        "missing_values": missing_values,
        "missing_by_column": missing_by_column,
    }

    logger.info(
        "Data processing completed: %s records",
        len(df)
    )

    return df, stats