"""
GitHub integration client for PR reviews and publishing (§10.1, §10.5).
Pure HTTP via httpx; never runs git binary or merges/approves.
"""

from __future__ import annotations

import re
from typing import Any

import httpx
import structlog

from app.core.config import get_settings
from app.core.errors import (
    BadRequestError,
    ForbiddenError,
    NotFoundError,
    PayloadTooLargeError,
    RateLimitedError,
    UpstreamError,
)

logger = structlog.get_logger(__name__)

GITHUB_PR_REGEX = re.compile(
    r"^https://github\.com/([a-zA-Z0-9_.-]+)/([a-zA-Z0-9_.-]+)/pull/(\d+)/?$"
)


def parse_github_pr_url(url: str) -> tuple[str, str, int] | None:
    """Parses owner, repo, and pull_number from a GitHub PR URL."""
    match = GITHUB_PR_REGEX.match(url.strip())
    if not match:
        return None
    return match.group(1), match.group(2), int(match.group(3))


def _raise_for_github(resp: httpx.Response) -> None:
    """Turn a failed GitHub answer into an error the user can act on."""
    if resp.status_code < 400:
        return
    logger.warning(
        "github_api_error", status=resp.status_code, url=str(resp.url), body=resp.text[:300]
    )
    if resp.status_code == 401:
        raise BadRequestError(
            "GitHub rejected the access token. Save a new one in Settings.",
            code="GITHUB_TOKEN_INVALID",
        )
    if resp.status_code == 429 or resp.headers.get("x-ratelimit-remaining") == "0":
        raise RateLimitedError("GitHub's hourly request limit is used up. Try again later.")
    if resp.status_code == 403:
        raise ForbiddenError(
            "GitHub refused this action. The access token needs read and write access to pull "
            "requests (and commit statuses) of this repository.",
            code="GITHUB_FORBIDDEN",
        )
    if resp.status_code == 404:
        raise NotFoundError(
            "GitHub could not find this pull request. Check the link. For a private repository, "
            "save a GitHub token that can read it in Settings.",
            code="GITHUB_PR_NOT_FOUND",
        )
    if resp.status_code == 406:
        raise PayloadTooLargeError("This pull request is too large for GitHub to send as a diff.")
    raise UpstreamError(f"GitHub answered with an error ({resp.status_code}). Try again later.")


def _fenced(code: str, language: str = "") -> str:
    """A code block whose fence is longer than any run of backticks inside it."""
    longest = max((len(run) for run in re.findall(r"`+", code)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}{language}\n{code}\n{fence}"


def _comment_body(finding: dict[str, Any]) -> str:
    parts = [
        f"**[{finding['severity'].upper()}] {finding['title']}** ({finding['category']})",
        str(finding["explanation"]),
    ]
    if finding.get("suggestion"):
        parts.append(f"**Suggested fix:** {finding['suggestion']}")
    if finding.get("suggested_code"):
        # GitHub's one-click "suggestion" replaces exactly the commented lines, so it is only
        # offered when the comment covers the lines the code was written for.
        language = "suggestion" if finding.get("exact_lines") else ""
        parts.append(_fenced(finding["suggested_code"], language))
    return "\n\n".join(parts)


class GitHubReviewClient:
    """
    Interacts with GitHub REST API for pull requests and review comments.
    """

    def __init__(self, api_url: str | None = None, token: str | None = None) -> None:
        self.api_url = (api_url or get_settings().GITHUB_API_URL).rstrip("/")
        self.token = token

    async def _request(
        self,
        method: str,
        path: str,
        token: str | None,
        accept: str = "application/vnd.github+json",
        payload: dict[str, Any] | None = None,
    ) -> httpx.Response:
        headers = {"Accept": accept, "User-Agent": "RepoGPT-CodeReview/1.0"}
        if token or self.token:
            headers["Authorization"] = f"Bearer {token or self.token}"
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                return await client.request(
                    method, f"{self.api_url}{path}", headers=headers, json=payload
                )
        except httpx.HTTPError as exc:
            raise UpstreamError("GitHub could not be reached. Try again in a moment.") from exc

    async def fetch_pr_details(
        self,
        owner: str,
        repo: str,
        pull_number: int,
        custom_token: str | None = None,
    ) -> dict[str, Any]:
        """Fetches PR metadata (title, body, base SHA, head SHA)."""
        resp = await self._request(
            "GET", f"/repos/{owner}/{repo}/pulls/{pull_number}", custom_token
        )
        _raise_for_github(resp)
        details: dict[str, Any] = resp.json()
        return details

    async def fetch_pr_diff(
        self,
        owner: str,
        repo: str,
        pull_number: int,
        custom_token: str | None = None,
    ) -> str:
        """Fetches unified diff for the PR."""
        resp = await self._request(
            "GET",
            f"/repos/{owner}/{repo}/pulls/{pull_number}",
            custom_token,
            accept="application/vnd.github.v3.diff",
        )
        _raise_for_github(resp)
        return resp.text

    async def set_commit_status(
        self,
        owner: str,
        repo: str,
        sha: str,
        state: str,
        description: str,
        target_url: str | None = None,
        custom_token: str | None = None,
    ) -> None:
        """Shows the review next to a commit: ``pending``, ``success``, ``failure`` or ``error``."""
        payload = {"state": state, "description": description[:140], "context": "RepoGPT review"}
        if target_url:
            payload["target_url"] = target_url
        resp = await self._request(
            "POST", f"/repos/{owner}/{repo}/statuses/{sha}", custom_token, payload=payload
        )
        _raise_for_github(resp)

    async def publish_review_comments(
        self,
        owner: str,
        repo: str,
        pull_number: int,
        summary: str,
        accepted_findings: list[dict[str, Any]],
        custom_token: str | None = None,
        commit_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Publishes accepted review findings as a COMMENT review (§10.5).
        Never approves or requests changes.

        ``commit_id`` is the reviewed commit: line numbers belong to it, not to later pushes.
        """
        if not custom_token and not self.token:
            raise BadRequestError("A GitHub personal access token is needed to publish reviews.")

        comments: list[dict[str, Any]] = []
        for f in accepted_findings:
            comment = {
                "path": f["path"],
                "line": f["end_line"],
                "side": "RIGHT",
                "body": _comment_body(f),
            }
            if f["start_line"] < f["end_line"]:
                comment |= {"start_line": f["start_line"], "start_side": "RIGHT"}
            comments.append(comment)

        payload: dict[str, Any] = {
            "body": summary or "Automated review findings generated via RepoGPT.",
            "event": "COMMENT",  # Mandatory requirement (§10.5)
            "comments": comments,
        }
        if commit_id:
            payload["commit_id"] = commit_id

        path = f"/repos/{owner}/{repo}/pulls/{pull_number}/reviews"
        resp = await self._request("POST", path, custom_token, payload=payload)
        if resp.status_code == 422 and comments:
            # A line GitHub does not accept fails the whole review. Post the findings as text.
            logger.warning("github_line_comments_refused", body=resp.text[:300])
            listed = [
                f"`{f['path']}` lines {f['start_line']}-{f['end_line']}\n\n{_comment_body({**f, 'exact_lines': False})}"
                for f in accepted_findings
            ]
            payload = {
                "body": "\n\n---\n\n".join([payload["body"], *listed]),
                "event": "COMMENT",
            }
            resp = await self._request("POST", path, custom_token, payload=payload)
        _raise_for_github(resp)
        review: dict[str, Any] = resp.json()
        return review
