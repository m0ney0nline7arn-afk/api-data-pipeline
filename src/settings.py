"""Local application paths and runtime defaults."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

DATABASE_PATH = Path(os.getenv("PIPELINE_DB_PATH", "data/pipeline.sqlite3"))
EXPORT_DIR = Path(os.getenv("PIPELINE_EXPORT_DIR", "data/exports"))
LOG_DIR = Path(os.getenv("PIPELINE_LOG_DIR", "logs"))
