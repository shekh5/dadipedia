"""AWS settings from environment variables (or the repo-root .env)."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

REGION = os.getenv("AWS_REGION", "ap-south-1")
BUCKET = os.getenv("S3_BUCKET") or os.getenv("BUCKET", "")
TABLE = os.getenv("DDB_TABLE") or os.getenv("TABLE", "andaaz_recipes")
VOCAB_NAME = os.getenv("TRANSCRIBE_VOCAB", "dadipedia-kitchen-hi")
# "A" = hi-IN + custom vocabulary, "B" = multi-language hi-IN + en-IN
TRANSCRIBE_CONFIG = os.getenv("TRANSCRIBE_CONFIG", "A").upper()
