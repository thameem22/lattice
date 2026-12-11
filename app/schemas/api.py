from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class WorkflowRegister(BaseModel):
    yaml: str = Field(min_length=1)


class WorkflowDefRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    version: int
    description: str | None
    graph: dict[str, Any]
    created_by: str
    created_at: datetime


class WorkflowStart(BaseModel):
    workflow_id: str
    input: dict[str, Any] | None = None
    idempotency_key: str | None = Field(default=None, max_length=128)


class ActivityRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    workflow_run_id: str
    activity_key: str
    activity_type: str
    status: str
    config: dict[str, Any] | None
    attempt: int
    max_attempts: int
    expected_seq: int
    attempt_token: str | None
    worker_id: str | None
    mutex_name: str | None
    error_message: str | None
    output_payload: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class WorkflowRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    workflow_id: str
    status: str
    input_payload: dict[str, Any] | None
    context_payload: dict[str, Any] | None = None
    idempotency_key: str | None
    created_by: str
    created_at: datetime
    updated_at: datetime
    activities: list[ActivityRead] = []


class WorkflowStatusRead(BaseModel):
    workflow_run_id: str
    status: str
    counts: dict[str, int]
    by_type: dict[str, dict[str, int]]
    total_activities: int


class ClaimRequest(BaseModel):
    worker_id: str = Field(min_length=1, max_length=128)


class ClaimResponse(BaseModel):
    activity: ActivityRead
    attempt_token: str
    execution: dict[str, Any] | None = None


class ActivityCatalogItem(BaseModel):
    type: str
    category: str
    summary: str
    description: str
    claimed_by_worker: bool
    fields: list[dict[str, Any]]
    yaml_example: str
    notes: list[str]
    required_fields: list[str]


class ReportRequest(BaseModel):
    worker_id: str = Field(min_length=1, max_length=128)
    attempt_token: str = Field(min_length=1)
    seq: int = Field(ge=1)
    outcome: Literal["succeeded", "failed"]
    output: dict[str, Any] | None = None
    error_message: str | None = None
