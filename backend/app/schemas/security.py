"""Response schemas for the plain-English security check and the package check."""

from datetime import datetime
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


ProblemSeverity = Literal["critical", "high", "moderate", "low", "unknown"]


class PackageProblem(BaseModel):
    id: str
    summary: str
    severity: ProblemSeverity
    fixed_in: str | None = None
    url: str


class VulnerablePackage(BaseModel):
    ecosystem: str
    name: str
    version: str
    files: list[str]
    upgrade_to: str | None = None  # the version without any of the problems, when there is one
    problems: list[PackageProblem]


class PackageCheckResponse(BaseModel):
    commit_sha: str
    checked_at: datetime
    files: list[str]  # lockfiles that were read
    packages_checked: int
    incomplete: bool = False  # more packages or problems than one check looks at
    vulnerable: list[VulnerablePackage]
