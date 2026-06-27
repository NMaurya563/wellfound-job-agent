#!/usr/bin/env python3
"""
Wellfound Job Agent:

  1. Fetch recent jobs in India + Remote (no role filter, Most recent sort)
  2. Skip jobs already applied to or posted more than 2 days ago
  3. Lenient match against resume (score 4+)
  4. Apply + Telegram notification
"""

import asyncio
import sys
import traceback
from datetime import datetime, timezone

from applier import apply_to_jobs
from config import LOGS_DIR, MAX_JOB_AGE_DAYS, SEARCH_LOCATIONS
from job_matcher import match_jobs
from notifier import RunSummary, send_run_summary
from scraper import scrape_and_save
from utils import filter_eligible_jobs, load_applied_job_ids


def _setup_logging():
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / f"run_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.log"

    class Tee:
        def __init__(self, *streams):
            self.streams = streams

        def write(self, data):
            for stream in self.streams:
                stream.write(data)
                stream.flush()

        def flush(self):
            for stream in self.streams:
                stream.flush()

    log_handle = log_file.open("a", encoding="utf-8")
    sys.stdout = Tee(sys.__stdout__, log_handle)
    sys.stderr = Tee(sys.__stderr__, log_handle)
    return log_file


async def run_pipeline() -> RunSummary:
    started_at = datetime.now(timezone.utc).isoformat()
    summary = RunSummary(status="success", started_at=started_at)

    print("=" * 60)
    print("  WELLFOUND JOB AGENT")
    print(f"  {started_at}")
    print("=" * 60)

    applied_ids = load_applied_job_ids()
    print(f"\nAlready applied to {len(applied_ids)} jobs (will skip these)")

    # ── Step 1: Find recent jobs ───────────────────────────────
    locations = " + ".join(SEARCH_LOCATIONS)
    print(f"\n[1/3] FIND — recent jobs ({locations}, ≤{MAX_JOB_AGE_DAYS} days old)...")
    scraped_jobs = await scrape_and_save()
    summary.scraped = len(scraped_jobs)

    eligible = filter_eligible_jobs(scraped_jobs, applied_ids, MAX_JOB_AGE_DAYS)
    summary.new_jobs = len(eligible)
    print(f"       {summary.new_jobs} eligible jobs to evaluate")

    if not eligible:
        summary.status = "no_new_jobs"
        return summary

    for job in eligible:
        posted = job.get("posted_label") or "recent"
        remote = " [remote]" if job.get("remote") else ""
        print(f"       • {job['title']} @ {job.get('company', '?')} ({posted}){remote}")

    # ── Step 2: Lenient match ──────────────────────────────────
    print("\n[2/3] IDENTIFY — technical roles only, match against resume...")
    matched_jobs = match_jobs(jobs=eligible)
    summary.matched = len(matched_jobs)
    summary.matched_jobs = matched_jobs

    if not matched_jobs:
        summary.status = "no_matches"
        return summary

    # ── Step 3: Apply (never re-apply logged jobs) ─────────────
    print(f"\n[3/3] APPLY — submitting {len(matched_jobs)} application(s)...")
    applied, failed = await apply_to_jobs(matched_jobs)
    summary.applied = len(applied)
    summary.applied_jobs = applied
    summary.failed_jobs = failed
    summary.status = "success"

    print("\n" + "=" * 60)
    print(f"  DONE — applied to {summary.applied}/{summary.matched} matched jobs")
    print("=" * 60)

    return summary


def main():
    log_file = _setup_logging()
    print(f"Python: {sys.executable}")
    print(f"Log: {log_file}\n")
    summary = RunSummary(status="error", started_at=datetime.now(timezone.utc).isoformat())

    try:
        summary = asyncio.run(run_pipeline())
    except KeyboardInterrupt:
        summary.error = "Interrupted by user"
        print("\nInterrupted.")
        sys.exit(1)
    except Exception:
        summary.error = traceback.format_exc()
        print(f"\nFatal error:\n{summary.error}")
        sys.exit(1)
    finally:
        send_run_summary(summary)


if __name__ == "__main__":
    main()
