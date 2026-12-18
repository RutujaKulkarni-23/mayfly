"""Read-only GitHub REST API client for Mayfly preview environments."""

import os
from dataclasses import dataclass

import httpx

from scripts.orphans import REPO as DEFAULT_REPO

PREVIEW_LABEL = "preview"


class GitHubError(RuntimeError):
    """Raised when the GitHub API cannot be reached or returns an error."""


@dataclass(frozen=True)
class PullRequestInfo:
    number: int
    title: str
    author: str
    state: str
    html_url: str | None
    has_preview_label: bool


def get_github_token() -> str | None:
    """Read the GitHub token from the same env vars as scripts/orphans.py."""
    return os.environ.get("MAYFLY_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN") or None


def is_orphan_state(pr_state: str | None) -> bool:
    """Match scripts/orphans.py: a pr-* namespace is orphaned when PR state != 'open'."""
    return pr_state != "open"


def _headers(token: str | None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "mayfly-console",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _parse_pr(payload: dict) -> PullRequestInfo:
    labels = [lbl.get("name", "") for lbl in payload.get("labels", [])]
    return PullRequestInfo(
        number=int(payload["number"]),
        title=str(payload.get("title") or ""),
        author=str((payload.get("user") or {}).get("login") or "unknown"),
        state=str(payload.get("state") or "unknown"),
        html_url=payload.get("html_url"),
        has_preview_label=PREVIEW_LABEL in labels,
    )


def list_open_labelled_prs(
    token: str | None = None,
    repo: str = DEFAULT_REPO,
    label: str = PREVIEW_LABEL,
) -> dict[int, PullRequestInfo]:
    """Return open pull requests carrying the preview label, keyed by PR number."""
    url = f"https://api.github.com/repos/{repo}/pulls"
    params = {"state": "open", "per_page": 100}
    try:
        with httpx.Client(timeout=15.0) as http:
            resp = http.get(url, headers=_headers(token), params=params)
    except httpx.HTTPError as exc:
        raise GitHubError(f"GitHub API request failed: {exc}") from exc

    if resp.status_code >= 400:
        raise GitHubError(f"GitHub API returned HTTP {resp.status_code}: {resp.text[:200]}")

    result: dict[int, PullRequestInfo] = {}
    for item in resp.json():
        pr = _parse_pr(item)
        if label in [lbl.get("name", "") for lbl in item.get("labels", [])]:
            result[pr.number] = pr
    return result


def fetch_pr_by_number(
    pr_number: int,
    token: str | None = None,
    repo: str = DEFAULT_REPO,
) -> PullRequestInfo:
    """Fetch a single PR by number (used for pr-* namespaces not in the open list)."""
    url = f"https://api.github.com/repos/{repo}/pulls/{pr_number}"
    try:
        with httpx.Client(timeout=15.0) as http:
            resp = http.get(url, headers=_headers(token))
    except httpx.HTTPError as exc:
        raise GitHubError(f"GitHub API request failed for PR #{pr_number}: {exc}") from exc

    if resp.status_code == 404:
        return PullRequestInfo(
            number=pr_number,
            title="(not found)",
            author="unknown",
            state="not_found",
            html_url=None,
            has_preview_label=False,
        )
    if resp.status_code >= 400:
        raise GitHubError(
            f"GitHub API returned HTTP {resp.status_code} for PR #{pr_number}: {resp.text[:200]}"
        )
    return _parse_pr(resp.json())


if __name__ == "__main__":
    from console.k8s import list_k8s_environments

    token = get_github_token()
    repo = os.environ.get("MAYFLY_REPO", DEFAULT_REPO)
    open_prs = list_open_labelled_prs(token=token, repo=repo)
    print(f"Open '{PREVIEW_LABEL}' PRs in {repo}: {list(open_prs.keys())}")

    for env in list_k8s_environments():
        pr = open_prs.get(env.pr_number) or fetch_pr_by_number(env.pr_number, token=token, repo=repo)
        orphan = is_orphan_state(pr.state)
        print(
            f"{env.namespace}\tPR #{pr.number} [{pr.state}] "
            f"'{pr.title}' by @{pr.author}\torphan={orphan}"
        )
