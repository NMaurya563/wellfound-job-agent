"""Filter jobs to technical engineering/AI roles only."""

import re
from typing import Any

EXCLUDE_TITLE_PATTERNS = [
    r"content writer",
    r"creative writer",
    r"copywriter",
    r"copy writer",
    r"\bwriter\b",
    r"\bsales\b",
    r"account executive",
    r"outreach specialist",
    r"business owner",
    r"licensee",
    r"tax analyst",
    r"policy admin",
    r"\btutor\b",
    r"recruiting",
    r"\bhr\b",
    r"recruiter",
    r"digital marketing",
    r"seo specialist",
    r"customer support",
    r"virtual assistant",
    r"data entry",
    r"international sales",
    r"cx analytics",
    r"business development",
    r"marketing manager",
    r"product manager",
    r"designer",
    r"ux designer",
    r"ui designer",
]

INCLUDE_TITLE_PATTERNS = [
    r"\bsoftware\b",
    r"software engineer",
    r"software developer",
    r"software enginner",
    r"\bdeveloper\b",
    r"\bengineer\b",
    r"backend",
    r"frontend",
    r"front-end",
    r"full stack",
    r"fullstack",
    r"full-stack",
    r"\bsde\b",
    r"ai engineer",
    r"ml engineer",
    r"machine learning",
    r"data engineer",
    r"data scientist",
    r"devops",
    r"platform engineer",
    r"infra",
    r"gen ai",
    r"genai",
    r"agentic",
    r"llm",
    r"python",
    r"technical lead",
    r"tech lead",
    r"technical manager",
    r"staff engineer",
    r"sre\b",
    r"site reliability",
]


def is_technical_role(job: dict[str, Any], preferred_roles: list[str] | None = None) -> bool:
    title = job.get("title", "").lower()

    for pattern in EXCLUDE_TITLE_PATTERNS:
        if re.search(pattern, title, re.IGNORECASE):
            return False

    if preferred_roles:
        normalized_roles = [role.strip().lower() for role in preferred_roles if role.strip()]
        if normalized_roles and any(re.search(re.escape(role), title) for role in normalized_roles):
            return True

    for pattern in INCLUDE_TITLE_PATTERNS:
        if re.search(pattern, title, re.IGNORECASE):
            return True

    return False


def filter_technical_jobs(
    jobs: list[dict[str, Any]], preferred_roles: list[str] | None = None
) -> list[dict[str, Any]]:
    kept = []
    skipped = 0
    for job in jobs:
        if is_technical_role(job, preferred_roles=preferred_roles):
            kept.append(job)
        else:
            skipped += 1
            print(f"  Skip (non-technical): {job.get('title', '?')}")
    if skipped:
        print(f"  Filtered out {skipped} non-technical roles")
    return kept
