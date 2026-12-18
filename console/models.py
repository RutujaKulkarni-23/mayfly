"""Pydantic models for the Mayfly read-only console."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

FilterMode = Literal["all", "healthy", "orphaned"]


class EnvironmentRow(BaseModel):
    namespace: str
    age: str
    pods_ready: int
    pods_total: int
    sync_status: str | None
    health_status: str | None
    quota_summary: str | None
    preview_url: str | None
    commit: str | None
    pr_number: int
    pr_title: str
    pr_author: str
    pr_state: str
    pr_url: str | None
    orphan: bool
    healthy: bool


class EnvironmentsResponse(BaseModel):
    fetched_at: datetime
    repo: str
    filter: FilterMode
    total_count: int
    environments: list[EnvironmentRow]
