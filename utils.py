"""Shared utilities for browser setup, job tracking, and parsing."""

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from playwright.async_api import BrowserContext, Page, async_playwright

from config import (
    APPLIED_JOBS_PATH,
    BROWSER_DATA_DIR,
    HEADLESS,
    PAGE_LOAD_DELAY_SEC,
    RESUME_PATH,
    USE_CHROME_CHANNEL,
)

JOB_URL_PATTERN = re.compile(r"wellfound\.com/jobs/(\d+)-")


def extract_job_id(url: str) -> str | None:
    match = JOB_URL_PATTERN.search(url)
    return match.group(1) if match else None


def load_resume() -> str:
    return RESUME_PATH.read_text(encoding="utf-8")


def load_applied_jobs(path: Path = APPLIED_JOBS_PATH) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else []


def save_applied_jobs(jobs: list[dict[str, Any]], path: Path = APPLIED_JOBS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2, ensure_ascii=False)


def is_job_applied(job_id: str, applied_jobs: list[dict[str, Any]]) -> bool:
    return any(entry.get("job_id") == job_id for entry in applied_jobs)


def load_applied_job_ids() -> set[str]:
    return {e["job_id"] for e in load_applied_jobs() if e.get("job_id")}


def parse_posted_age_days(posted_label: str) -> int | None:
    """Parse Wellfound posted text into approximate age in days."""
    if not posted_label:
        return None
    text = posted_label.upper().strip()
    if "TODAY" in text:
        return 0
    if "YESTERDAY" in text:
        return 1
    match = re.search(r"POSTED\s+(\d+)\s+DAY", text)
    if match:
        return int(match.group(1))
    match = re.search(r"POSTED\s+(\d+)\s+WEEK", text)
    if match:
        return int(match.group(1)) * 7
    match = re.search(r"POSTED\s+(\d+)\s+MONTH", text)
    if match:
        return int(match.group(1)) * 30
    return None


def is_job_recent(job: dict[str, Any], max_days: int) -> bool:
    """True if job was posted within max_days (uses timestamp or POSTED label)."""
    live_start = job.get("live_start_at")
    if live_start:
        try:
            posted = datetime.fromtimestamp(int(live_start), tz=timezone.utc)
            age = (datetime.now(timezone.utc) - posted).days
            return age <= max_days
        except (TypeError, ValueError, OSError):
            pass

    age = parse_posted_age_days(job.get("posted_label", ""))
    if age is not None:
        return age <= max_days

    # Unknown age — include (don't skip jobs missing date metadata)
    return True


def filter_eligible_jobs(
    jobs: list[dict[str, Any]],
    applied_ids: set[str],
    max_age_days: int,
) -> list[dict[str, Any]]:
    """Keep jobs that are recent, not already applied, and have a valid id."""
    eligible = []
    skipped_applied = skipped_old = 0

    for job in jobs:
        job_id = job.get("job_id") or extract_job_id(job.get("url", ""))
        if not job_id:
            continue
        job["job_id"] = job_id

        if job_id in applied_ids:
            skipped_applied += 1
            continue

        if not is_job_recent(job, max_age_days):
            skipped_old += 1
            continue

        eligible.append(job)

    if skipped_applied:
        print(f"  Skipped {skipped_applied} already applied")
    if skipped_old:
        print(f"  Skipped {skipped_old} older than {max_age_days} days")

    return eligible


def log_applied_job(
    job: dict[str, Any],
    match_score: float,
    applied_jobs: list[dict[str, Any]],
) -> None:
    job_id = job.get("job_id") or extract_job_id(job.get("url", ""))
    if not job_id:
        return
    applied_jobs.append(
        {
            "job_id": job_id,
            "title": job.get("title", ""),
            "company": job.get("company", ""),
            "url": job.get("url", ""),
            "match_score": match_score,
            "applied_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    save_applied_jobs(applied_jobs)


async def is_page_blocked(page: Page) -> bool:
    """Detect DataDome / bot block (empty page or captcha)."""
    return await page.evaluate(
        """() => {
            const bodyLen = document.body?.innerText?.trim().length || 0;
            const title = document.title || '';
            const hasNext = !!document.getElementById('__NEXT_DATA__');
            const hasJobs = document.querySelectorAll('a[href*="/jobs/"]').length > 0;
            if (hasNext || hasJobs || bodyLen > 500) return false;
            if (title === 'wellfound.com' || bodyLen === 0) return true;
            const text = document.body.innerText.toLowerCase();
            return text.includes('verify you are human') || text.includes('access denied');
        }"""
    )


async def wait_for_wellfound_content(page: Page, timeout_ms: int = 90000) -> bool:
    """Wait until job data or __NEXT_DATA__ is present."""
    try:
        await page.wait_for_function(
            """() => {
                const hasNext = !!document.getElementById('__NEXT_DATA__');
                const jobLinks = document.querySelectorAll('a[href*="/jobs/"]').length;
                const bodyLen = document.body?.innerText?.trim().length || 0;
                return hasNext || jobLinks > 0 || bodyLen > 500;
            }""",
            timeout=timeout_ms,
        )
        return True
    except Exception:
        return False


async def handle_block_if_needed(page: Page) -> None:
    """Pause for manual CAPTCHA / unblock when DataDome blocks the session."""
    if not await is_page_blocked(page):
        return

    if HEADLESS:
        raise RuntimeError(
            "Wellfound blocked this session (DataDome). Run `python3 scraper.py` "
            "interactively with Chrome, complete any CAPTCHA, then retry."
        )

    print("\n" + "!" * 60)
    print("Wellfound appears to be blocking automated access (DataDome).")
    print("In the Chrome window:")
    print("  1. Complete any CAPTCHA / verification if shown")
    print("  2. Wait until you see job listings")
    print("  3. Press Enter here to continue")
    print("!" * 60 + "\n")
    input()

    ready = await wait_for_wellfound_content(page, timeout_ms=120000)
    if not ready:
        raise RuntimeError("Page still blocked after manual intervention.")


async def create_browser_context(headless: bool | None = None) -> tuple[Any, BrowserContext]:
    """
    Launch a persistent browser context.

    Uses system Chrome by default — Wellfound's DataDome blocks Playwright's
    bundled Chromium, but real Chrome with a saved profile works.
    """
    if headless is None:
        headless = HEADLESS

    playwright = await async_playwright().start()
    BROWSER_DATA_DIR.mkdir(parents=True, exist_ok=True)

    launch_kwargs: dict[str, Any] = {
        "user_data_dir": str(BROWSER_DATA_DIR),
        "headless": headless,
        "viewport": {"width": 1280, "height": 900},
        "args": ["--disable-blink-features=AutomationControlled"],
        "ignore_default_args": ["--enable-automation"],
    }

    if USE_CHROME_CHANNEL:
        launch_kwargs["channel"] = "chrome"

    context = await playwright.chromium.launch_persistent_context(**launch_kwargs)
    await context.add_init_script(
        """
        Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        window.chrome = window.chrome || { runtime: {} };
        """
    )
    return playwright, context


async def navigate_wellfound(page: Page, url: str) -> None:
    """Navigate and wait for Wellfound content, handling blocks."""
    await page.goto(url, wait_until="domcontentloaded", timeout=90000)
    await page.wait_for_timeout(PAGE_LOAD_DELAY_SEC * 1000)

    if not await wait_for_wellfound_content(page, timeout_ms=60000):
        await handle_block_if_needed(page)

    if await is_page_blocked(page):
        await handle_block_if_needed(page)


async def ensure_logged_in(page: Page) -> None:
    """Open Wellfound jobs page and pause for manual login on first run."""
    await navigate_wellfound(page, "https://wellfound.com/jobs")

    logged_in = await page.evaluate(
        """() => {
            const text = document.body?.innerText?.toLowerCase() || '';
            const hasSignIn = text.includes('log in') && !text.includes('log out');
            const hasProfile = !!document.querySelector('[data-test="NavBarProfile"], a[href*="/profile"]');
            return hasProfile || !hasSignIn;
        }"""
    )

    if not logged_in:
        if HEADLESS:
            raise RuntimeError(
                "Not logged in to Wellfound. Run `python3 scraper.py` once interactively "
                "to log in and save your session before using headless/cron mode."
            )
        print("\n" + "=" * 60)
        print("Please log in to Wellfound in the Chrome window (optional but recommended).")
        print("Press Enter when ready to continue scraping.")
        print("=" * 60 + "\n")
        input()
        await page.wait_for_timeout(2000)
