import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from src.settings import LOG_DIR


LOG_DIR.mkdir(parents=True, exist_ok=True)

LOG_FILE = LOG_DIR / "pipeline.log"


def setup_logging():
    """Configure console and rotating file logs."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        handlers=[
            RotatingFileHandler(
                LOG_FILE,
                maxBytes=5_000_000,
                backupCount=3,
                encoding="utf-8"
            ),
            logging.StreamHandler()
        ],
        force=True
    )
