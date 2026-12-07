import logging

from src.logging_config import setup_logging
from src.api_client import fetch_data
from src.processor import process_data
from src.exporter import export_data


def main():
    setup_logging()

    logger = logging.getLogger(__name__)

    try:
        logger.info("API Data Pipeline started")

        data = fetch_data()

        df, stats = process_data(data)

        csv_path, excel_path = export_data(df)

        logger.info("Processing statistics: %s", stats)
        logger.info("CSV exported: %s", csv_path)
        logger.info("Excel exported: %s", excel_path)

        logger.info("API Data Pipeline completed successfully")

    except Exception:
        logger.exception("API Data Pipeline failed")
        raise


if __name__ == "__main__":
    main()