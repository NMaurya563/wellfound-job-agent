"""Auto-fill and submit Wellfound job applications."""

import asyncio
from typing import Any, Callable

import ollama
from playwright.async_api import Page

from wellfound_agent.browser.session import (
    create_browser_context,
    ensure_logged_in,
    navigate_wellfound,
)
from wellfound_agent.config import OLLAMA_MODEL
from wellfound_agent.notify.service import notify_job_applied
from wellfound_agent.storage.jobs import (
    extract_job_id,
    is_job_applied,
    load_applied_jobs,
    log_applied_job,
)
from wellfound_agent.storage.resume import load_resume

COVER_NOTE = (
    "Hi — I'm a Generative AI Engineer with production experience in Python, "
    "FastAPI, LangChain, RAG, and LLM systems. Excited about this role and happy "
    "to share more about my work."
)


async def _is_external_apply_only(page: Page) -> bool:
    return await page.evaluate(
        """() => {
            const t = document.body.innerText.toLowerCase();
            return t.includes("company's website")
                || t.includes("apply on company")
                || t.includes("apply on the company");
        }"""
    )


async def _is_already_applied(page: Page) -> bool:
    return await page.evaluate(
        """() => {
            const applyButtons = [...document.querySelectorAll('button.styles_applyButton__7gnpI')];
            for (const btn of applyButtons) {
                const text = btn.innerText.trim().toLowerCase();
                if (text.includes('applied') || text.includes('✓')) return true;
            }
            const header = document.querySelector('h1, h2, [class*="jobTitle"]');
            const section = header?.closest('div')?.parentElement || document.body;
            const sectionText = section.innerText || '';
            if (/✓\\\\s*applied/i.test(sectionText)) return true;
            if (/you applied/i.test(sectionText.toLowerCase())) return true;
            return false;
        }"""
    )


async def _click_apply_button(page: Page) -> bool:
    locators = [
        page.locator("button.styles_applyButton__7gnpI").filter(has_text="Apply").first,
        page.get_by_role("button", name="Apply", exact=True).first,
    ]
    for loc in locators:
        try:
            if await loc.count() > 0 and await loc.is_visible():
                text = (await loc.inner_text()).lower()
                if "applied" in text:
                    return False
                await loc.click()
                return True
        except Exception:
            continue
    return False


def generate_cover_note(job: dict[str, Any], resume: str | None = None) -> str:
    prompt = f"""You are writing a short cover note for a job application.
Write one concise professional paragraph (60-90 words) explaining why the candidate is a good fit for the role.
Use the resume details only. Do not mention that you are an AI. Do not include bullets or markdown.
Return only the cover note text.

RESUME:
{resume or load_resume()}

JOB TITLE: {job.get('title', 'Unknown')}
COMPANY: {job.get('company', 'Unknown')}
DESCRIPTION:
{job.get('description', '')[:4000]}
"""

    try:
        response = ollama.chat(
            model=OLLAMA_MODEL,
            messages=[{"role": "user", "content": prompt}],
        )
        note = response["message"]["content"].strip().strip('"').strip("'")
        if note and len(note) > 20:
            return note
    except Exception as exc:
        print(f"  Cover note generation failed: {exc}")

    return COVER_NOTE


async def _fill_cover_note(page: Page, job: dict[str, Any]) -> None:
    try:
        note = generate_cover_note(job)
        selectors = [
            'textarea[name="userNote"]',
            'textarea[name="coverLetter"]',
            'textarea[name="whyInterested"]',
            'textarea[id*="note"]',
            'textarea[placeholder*="interested"]',
            'textarea[placeholder*="why"]',
            'textarea',
        ]
        for selector in selectors:
            field = page.locator(selector).first
            if await field.count() > 0 and await field.is_visible():
                await field.fill(note)
                return
    except Exception:
        pass


async def _submit_application(page: Page, job: dict[str, Any]) -> bool:
    await page.wait_for_timeout(2000)
    await _fill_cover_note(page, job)

    locators = [
        page.get_by_role("button", name="Send application", exact=False),
        page.locator('button:has-text("Send application")'),
        page.get_by_role("button", name="Apply now", exact=False),
    ]
    for loc in locators:
        try:
            if await loc.count() > 0 and await loc.first.is_visible():
                await loc.first.click()
                await page.wait_for_timeout(3000)
                return True
        except Exception:
            continue
    return False


async def apply_to_job(page: Page, job: dict[str, Any], applied_jobs_log: list) -> tuple[bool, str]:
    url = job.get("url", "")
    if not url:
        return False, "no URL"

    print(f"\n  Applying: {job.get('title')} @ {job.get('company')}")

    try:
        await navigate_wellfound(page, url)

        if await _is_external_apply_only(page):
            return False, "external apply only (company website)"

        if await _is_already_applied(page):
            log_applied_job(job, job.get("match_score", 0), applied_jobs_log)
            return True, "already applied"

        if not await _click_apply_button(page):
            return False, "Apply button not found"

        if not await _submit_application(page, job):
            return False, "Send application button not found"

        if await _is_already_applied(page):
            return True, "submitted"

        return False, "could not confirm submission"

    except Exception as exc:
        return False, str(exc)


async def apply_to_jobs(
    jobs: list[dict[str, Any]],
    skip_applied: bool = True,
    on_applied: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    applied_jobs_log = load_applied_jobs()
    successful: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []

    jobs_to_apply = []
    for job in jobs:
        job_id = job.get("job_id") or extract_job_id(job.get("url", ""))
        if not job_id:
            continue
        job["job_id"] = job_id
        if skip_applied and is_job_applied(job_id, applied_jobs_log):
            print(f"  Skip (already in log): {job.get('title')}")
            continue
        jobs_to_apply.append(job)

    if not jobs_to_apply:
        print("  No new jobs to apply to.")
        return successful, failed

    playwright, context = await create_browser_context(headless=False)
    try:
        page = context.pages[0] if context.pages else await context.new_page()
        await ensure_logged_in(page)

        for job in jobs_to_apply:
            success, reason = await apply_to_job(page, job, applied_jobs_log)
            if success:
                if not is_job_applied(job["job_id"], applied_jobs_log):
                    log_applied_job(job, job.get("match_score", 0), applied_jobs_log)
                successful.append(job)
                print(f"    ✓ {reason}")
                (on_applied or notify_job_applied)(job)
            else:
                job["fail_reason"] = reason
                failed.append(job)
                print(f"    ✗ {reason}")
            await asyncio.sleep(2)

    finally:
        await context.close()
        await playwright.stop()

    print(f"\n  Applied: {len(successful)}/{len(jobs_to_apply)}")
    return successful, failed
