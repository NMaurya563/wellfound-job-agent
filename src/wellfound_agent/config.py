"""Application configuration and path resolution."""

import os
from pathlib import Path

# Project root: wellfound-agent/ (two levels above this package)
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _parse_csv_env(key: str, default: str = "") -> list[str]:
    raw_value = os.environ.get(key, default)
    if not raw_value:
        return []
    return [
        item.strip().strip('"').strip("'")
        for item in raw_value.split(",")
        if item.strip()
    ]


def _load_dotenv() -> None:
    env_path = PROJECT_ROOT / ".env"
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
NAME = "Anurag Kumar"
EMAIL = "singhanurag1309@gmail.com"
PHONE = "9719877462"

# Search — locations + Most recent sort
SEARCH_LOCATIONS = _parse_csv_env("SEARCH_LOCATIONS", "India,Remote") or ["India", "Remote"]
SORT_ORDER = "Most recent"
SEARCH_ROLES = _parse_csv_env("SEARCH_ROLES", "")
SEARCH_ROLE_QUERY = os.environ.get("SEARCH_ROLE_QUERY", ", ".join(SEARCH_ROLES))

# Only consider jobs posted within this many days
MAX_JOB_AGE_DAYS = 2

# Matching — technical roles only; lenient on experience, strict on domain
MATCH_THRESHOLD = 5
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.1")
CANDIDATE_EXPERIENCE_YEARS = float(os.environ.get("CANDIDATE_EXPERIENCE_YEARS", "1"))

# Scraper limits (per location search)
MAX_JOBS_PER_LOCATION = 25
PAGE_LOAD_DELAY_SEC = 3

# Browser: use system Chrome (DataDome blocks bundled Chromium).
HEADLESS = os.environ.get("WELLFOUND_HEADLESS", "0") == "1"
USE_CHROME_CHANNEL = os.environ.get("WELLFOUND_USE_CHROME", "1") == "1"

# Telegram notifications
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

# Paths
DATA_DIR = PROJECT_ROOT / "data"
RESUME_PATH = PROJECT_ROOT / "resume.txt"
BROWSER_DATA_DIR = PROJECT_ROOT / ".wellfound_browser"
APPLIED_JOBS_PATH = DATA_DIR / "applied_jobs.json"
SCRAPED_JOBS_PATH = DATA_DIR / "scraped_jobs.json"
LOGS_DIR = PROJECT_ROOT / "logs"
