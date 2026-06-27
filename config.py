"""Shared configuration for the Wellfound job automation agent."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).parent


def _load_dotenv() -> None:
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

# Applicant details
NAME = "Akash Uppala"
EMAIL = "uppalaakash2004@gmail.com"
PHONE = "8688965399"
RESUME_PATH = BASE_DIR / "resume.txt"

# Search — locations + Most recent sort (no role/keyword filter)
SEARCH_LOCATIONS = ["India", "Remote"]
SORT_ORDER = "Most recent"

# Only consider jobs posted within this many days
MAX_JOB_AGE_DAYS = 2

# Matching — technical roles only; lenient on experience, strict on domain
MATCH_THRESHOLD = 5
OLLAMA_MODEL = "llama3.1"

# Paths
BROWSER_DATA_DIR = BASE_DIR / ".wellfound_browser"
APPLIED_JOBS_PATH = BASE_DIR / "applied_jobs.json"
SCRAPED_JOBS_PATH = BASE_DIR / "scraped_jobs.json"
LOGS_DIR = BASE_DIR / "logs"

# Scraper limits (per location search)
MAX_JOBS_PER_LOCATION = 25
PAGE_LOAD_DELAY_SEC = 3

# Browser: use system Chrome (DataDome blocks bundled Chromium).
HEADLESS = os.environ.get("WELLFOUND_HEADLESS", "0") == "1"
USE_CHROME_CHANNEL = os.environ.get("WELLFOUND_USE_CHROME", "1") == "1"

# Telegram notifications
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
