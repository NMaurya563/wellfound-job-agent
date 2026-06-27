"""Match scraped jobs against resume using local Ollama."""

import json
import re
from typing import Any

import ollama

from wellfound_agent.config import MATCH_THRESHOLD, OLLAMA_MODEL, SCRAPED_JOBS_PATH
from wellfound_agent.match.filter import filter_technical_jobs
from wellfound_agent.storage.resume import load_resume

SCORE_PATTERN = re.compile(r"(?:score|rating)[:\s]*(\d+(?:\.\d+)?)", re.IGNORECASE)
JSON_SCORE_PATTERN = re.compile(r'"score"\s*:\s*(\d+(?:\.\d+)?)')


def _build_prompt(resume: str, job: dict[str, Any]) -> str:
    description = job.get("description", "")[:6000]
    return f"""You are a job matching assistant for a SOFTWARE ENGINEER / AI ENGINEER candidate.

The candidate is a Generative AI Engineer and Python developer with ~1 year experience in:
Python, FastAPI, LangChain, LangGraph, RAG, LLMs, MongoDB, Redis, React, GCP, CI/CD.

Score ONLY technical engineering/AI roles. This job has already passed a technical title filter.

Scoring guide:
- 0-3: Wrong domain (sales, writing, finance, HR, unrelated)
- 4-5: Partial technical fit — some skill overlap, experience slightly short. OK to apply.
- 6-7: Good fit for a software/AI engineer role
- 8-10: Strong fit

Be lenient on years of experience (don't require 3+ years if skills match).
Be strict on domain — do NOT score 6+ for non-engineering work disguised as tech.

Respond with ONLY valid JSON:
{{"score": <number 0-10>, "reason": "<one sentence>"}}

RESUME:
{resume}

JOB TITLE: {job.get('title', 'Unknown')}
COMPANY: {job.get('company', 'Unknown')}
LOCATION: {job.get('location', 'Unknown')}

JOB DESCRIPTION:
{description}
"""


def _parse_score(response_text: str) -> tuple[float, str]:
    text = response_text.strip()

    try:
        data = json.loads(text)
        score = float(data.get("score", 0))
        reason = str(data.get("reason", ""))
        return min(max(score, 0), 10), reason
    except (json.JSONDecodeError, ValueError, TypeError):
        pass

    json_match = JSON_SCORE_PATTERN.search(text)
    if json_match:
        return float(json_match.group(1)), text[:200]

    score_match = SCORE_PATTERN.search(text)
    if score_match:
        return float(score_match.group(1)), text[:200]

    number_match = re.search(r"\b(\d+(?:\.\d+)?)\s*/\s*10\b", text)
    if number_match:
        return float(number_match.group(1)), text[:200]

    lone_number = re.search(r"\b([0-9]|10)(?:\.\d+)?\b", text)
    if lone_number:
        return float(lone_number.group(0)), text[:200]

    return 0.0, "Could not parse score from model response"


def score_job(resume: str, job: dict[str, Any]) -> dict[str, Any]:
    prompt = _build_prompt(resume, job)

    try:
        response = ollama.chat(
            model=OLLAMA_MODEL,
            messages=[{"role": "user", "content": prompt}],
        )
        content = response["message"]["content"]
    except Exception as exc:
        print(f"  Ollama error for {job.get('title')}: {exc}")
        return {**job, "match_score": 0.0, "match_reason": f"Ollama error: {exc}"}

    score, reason = _parse_score(content)
    return {**job, "match_score": score, "match_reason": reason}


def match_jobs(
    jobs: list[dict[str, Any]] | None = None,
    resume: str | None = None,
    threshold: float = MATCH_THRESHOLD,
) -> list[dict[str, Any]]:
    """Filter to technical roles, score against resume, return matches above threshold."""
    if jobs is None:
        if not SCRAPED_JOBS_PATH.exists():
            raise FileNotFoundError(
                f"No scraped jobs found at {SCRAPED_JOBS_PATH}. Run scrape first."
            )
        with SCRAPED_JOBS_PATH.open(encoding="utf-8") as f:
            jobs = json.load(f)

    print("\nFiltering to technical roles only...")
    jobs = filter_technical_jobs(jobs)

    if not jobs:
        print("  No technical roles to match.")
        return []

    resume = resume or load_resume()
    matched: list[dict[str, Any]] = []

    print(f"\nMatching {len(jobs)} technical jobs (threshold: {threshold}/10)...")

    for i, job in enumerate(jobs, 1):
        print(f"  [{i}/{len(jobs)}] {job.get('title', 'Unknown')} @ {job.get('company', '')}")
        scored = score_job(resume, job)
        score = scored["match_score"]
        reason = scored.get("match_reason", "")
        print(f"    Score: {score}/10 — {reason}")

        if score >= threshold:
            matched.append(scored)

    matched.sort(key=lambda j: j["match_score"], reverse=True)
    print(f"\n{len(matched)} jobs scored {threshold}+ out of {len(jobs)}")
    return matched
