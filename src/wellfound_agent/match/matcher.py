"""Match scraped jobs against resume using local Ollama."""

import json
import re
from typing import Any

import ollama

from wellfound_agent.config import (
    CANDIDATE_EXPERIENCE_YEARS,
    MATCH_THRESHOLD,
    OLLAMA_MODEL,
    SCRAPED_JOBS_PATH,
    SEARCH_ROLES,
)
from wellfound_agent.match.filter import filter_technical_jobs
from wellfound_agent.storage.resume import load_resume

SCORE_PATTERN = re.compile(r"(?:score|rating)[:\s]*(\d+(?:\.\d+)?)", re.IGNORECASE)
JSON_SCORE_PATTERN = re.compile(r'"score"\s*:\s*(\d+(?:\.\d+)?)')


def _estimate_experience_requirement(job: dict[str, Any]) -> int:
    text = f"{job.get('title', '')} {job.get('description', '')}".lower()
    if re.search(r"\b(intern|internship|graduate|entry[- ]level|junior|fresher|new grad)\b", text):
        return 0

    match = re.search(r"(\d+)\s*\+?\s*years?", text)
    if match:
        return int(match.group(1))

    range_match = re.search(r"(\d+)\s*-\s*(\d+)\s*years?", text)
    if range_match:
        return int(range_match.group(2))

    return 0


def _apply_experience_penalty(score: float, job: dict[str, Any], candidate_years: float) -> float:
    required_years = _estimate_experience_requirement(job)
    if required_years <= 0:
        return score
    if required_years <= candidate_years:
        return score

    if required_years >= 4 and candidate_years < 2:
        return 0.0

    penalty = (required_years - candidate_years) * 1.5
    return max(0.0, round(score - penalty, 1))


def _build_prompt(resume: str, job: dict[str, Any], candidate_years: float) -> str:
    description = job.get("description", "")[:12000]
    return f"""You are a job matching assistant for a SOFTWARE ENGINEER / AI ENGINEER candidate.

Return ONLY a raw JSON object. Do NOT include any markdown formatting like ```json ... ```, introductory text, or conversational filler. The output must strictly be parseable by json.loads().

The candidate is a Generative AI Engineer and Python developer with about {candidate_years} year(s) of experience in:
Python, FastAPI, LangChain, LangGraph, RAG, LLMs, MongoDB, Redis, React, GCP, CI/CD.

Score ONLY technical engineering/AI roles. This job has already passed a technical title filter.

Scoring guide:
- 0-3: Wrong domain (sales, writing, finance, HR, unrelated to software/AI dev).
- 4-5: Partial technical fit — some skill overlap, OR the job description clearly asks for much more experience than the candidate profile (e.g., Senior 5+ years). OK to apply.
- 6-7: Good fit — Matches software engineering roles with good python/backend stack, but lacks heavy GenAI focus.
- 8-10: Strong fit — Perfect match for a Generative AI/LLM developer role with high skill overlap.

Be strict on years of experience: if the job explicitly requires 4+ years and the candidate has only ~1 year, do not give a high score. Prefer to reject such roles unless the skills overlap extremely well and the title is clearly a strong match.
Be strict on domain — do NOT score 6+ for non-engineering work disguised as tech.

Respond with ONLY valid JSON:
{{"score": <number 0-10>, "reason": "<one sentence explanation>"}}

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


def score_job(resume: str, job: dict[str, Any], candidate_years: float = CANDIDATE_EXPERIENCE_YEARS) -> dict[str, Any]:
    prompt = _build_prompt(resume, job, candidate_years)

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
    adjusted_score = _apply_experience_penalty(score, job, candidate_years)
    if adjusted_score != score:
        reason = f"{reason} [adjusted for experience requirement]"
    return {**job, "match_score": adjusted_score, "match_reason": reason}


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
    jobs = filter_technical_jobs(jobs, preferred_roles=SEARCH_ROLES)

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
