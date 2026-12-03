"""Response schema for the plain-English pre-deploy security check."""

from typing import Literal

from pydantic import BaseModel


class SecurityLocation(BaseModel):
    path: str
    line: int | None = None


class SecurityFinding(BaseModel):
    id: str
    severity: Literal["urgent", "should_fix", "tip"]
    title: str
    why_it_matters: str
    how_to_fix: str
    passed: bool
    locations: list[SecurityLocation] = []
    detail: str | None = None


class SecurityVerdict(BaseModel):
    status: Literal["ready", "almost", "not_ready"]
    headline: str
    urgent: int
    should_fix: int
    tips: int
    passed: int


class SecurityCheckResponse(BaseModel):
    repo_id: str
    commit_sha: str | None = None
    files_checked: int
    verdict: SecurityVerdict
    summary: str
    summary_by_ai: bool
    findings: list[SecurityFinding]
    checked_at: str
