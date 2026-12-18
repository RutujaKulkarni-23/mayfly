"""Read-only Mayfly web console: live Kubernetes + GitHub projection."""

import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from console.github import (
    GitHubError,
    fetch_pr_by_number,
    get_github_token,
    is_orphan_state,
    list_open_labelled_prs,
)
from console.k8s import list_k8s_environments
from console.models import EnvironmentRow, EnvironmentsResponse, FilterMode
from scripts.orphans import REPO as DEFAULT_REPO

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

app = FastAPI(title="Mayfly Console", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


class UpstreamFetchError(RuntimeError):
    """Error naming which live upstream (Kubernetes or GitHub) failed."""

    def __init__(self, source: str, detail: str) -> None:
        self.source = source
        self.detail = detail
        super().__init__(f"{source}: {detail}")


def _is_healthy(row_orphan: bool, pods_ready: int, pods_total: int, sync: str | None, health: str | None) -> bool:
    return (
        not row_orphan
        and pods_total > 0
        and pods_ready == pods_total
        and sync == "Synced"
        and health == "Healthy"
    )


def _fetch_live_environments(filter_mode: FilterMode) -> EnvironmentsResponse:
    repo = os.environ.get("MAYFLY_REPO", DEFAULT_REPO)
    token = get_github_token()

    try:
        k8s_envs = list_k8s_environments()
    except Exception as exc:
        raise UpstreamFetchError("Kubernetes", str(exc)) from exc

    try:
        open_prs = list_open_labelled_prs(token=token, repo=repo)
        pr_map = dict(open_prs)
        for env in k8s_envs:
            if env.pr_number not in pr_map:
                pr_map[env.pr_number] = fetch_pr_by_number(env.pr_number, token=token, repo=repo)
    except GitHubError as exc:
        raise UpstreamFetchError("GitHub", str(exc)) from exc
    except Exception as exc:
        raise UpstreamFetchError("GitHub", str(exc)) from exc

    rows: list[EnvironmentRow] = []
    for env in k8s_envs:
        pr = pr_map[env.pr_number]
        orphan = is_orphan_state(pr.state)
        healthy = _is_healthy(orphan, env.pods_ready, env.pods_total, env.sync_status, env.health_status)
        rows.append(
            EnvironmentRow(
                namespace=env.namespace,
                age=env.age,
                pods_ready=env.pods_ready,
                pods_total=env.pods_total,
                sync_status=env.sync_status,
                health_status=env.health_status,
                quota_summary=env.quota_summary,
                preview_url=env.preview_url,
                commit=env.commit,
                pr_number=pr.number,
                pr_title=pr.title,
                pr_author=pr.author,
                pr_state=pr.state,
                pr_url=pr.html_url,
                orphan=orphan,
                healthy=healthy,
            )
        )

    if filter_mode == "healthy":
        filtered = [r for r in rows if r.healthy]
    elif filter_mode == "orphaned":
        filtered = [r for r in rows if r.orphan]
    else:
        filtered = rows

    return EnvironmentsResponse(
        fetched_at=datetime.now(timezone.utc),
        repo=repo,
        filter=filter_mode,
        total_count=len(rows),
        environments=filtered,
    )


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/environments", response_model=EnvironmentsResponse)
def api_environments(filter: FilterMode = Query("all")):
    try:
        return _fetch_live_environments(filter)
    except UpstreamFetchError as exc:
        return JSONResponse(
            status_code=502,
            content={
                "error": f"{exc.source} is unreachable or returned an error",
                "source": exc.source,
                "detail": exc.detail,
            },
        )


@app.get("/", response_class=HTMLResponse)
def index(request: Request, filter: FilterMode = Query("all")):
    try:
        data = _fetch_live_environments(filter)
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "data": data,
                "filter": filter,
                "error_source": None,
                "error_detail": None,
            },
        )
    except UpstreamFetchError as exc:
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "data": None,
                "filter": filter,
                "error_source": exc.source,
                "error_detail": exc.detail,
            },
            status_code=502,
        )
