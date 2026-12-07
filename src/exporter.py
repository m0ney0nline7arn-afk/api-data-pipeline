import logging
from pathlib import Path

import pandas as pd


logger = logging.getLogger(__name__)

OUTPUT_DIR = Path("output")


def export_data(df):
    """
    Export processed data to CSV and Excel.
    """

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    csv_path = OUTPUT_DIR / "api_data.csv"
    excel_path = OUTPUT_DIR / "api_data.xlsx"

    # Export CSV
    df.to_csv(
        csv_path,
        index=False,
        encoding="utf-8-sig"
    )

    # Export Excel
    df.to_excel(
        excel_path,
        index=False,
        engine="openpyxl"
    )

    logger.info("CSV exported: %s", csv_path)
    logger.info("Excel exported: %s", excel_path)

    return csv_path, excel_path