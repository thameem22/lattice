from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class PlanRegister(BaseModel):
    yaml: str = Field(min_length=1)


class PlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    version: int
    description: str | None
    graph: dict[str, Any]
    created_by: str
    created_at: datetime


class RunCreate(BaseModel):
    plan_id: str
    input: dict[str, Any] | None = None


class StepRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    run_id: str
    step_key: str
    step_type: str
    status: str
    expected_seq: int
    fence_token: str | None
    worker_id: str | None
    lease_name: str | None
    attempt: int
    max_attempts: int
    error_message: str | None
    output_payload: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class RunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    plan_id: str
    status: str
    input_payload: dict[str, Any] | None
    created_by: str
    created_at: datetime
    updated_at: datetime
    steps: list[StepRead] = []


class ClaimRequest(BaseModel):
    worker_id: str = Field(min_length=1, max_length=128)


class ClaimResponse(BaseModel):
    step: StepRead
    fence_token: str


class ReportRequest(BaseModel):
    worker_id: str = Field(min_length=1, max_length=128)
    fence_token: str = Field(min_length=1)
    seq: int = Field(ge=1)
    status: Literal["succeeded", "failed"]
    output: dict[str, Any] | None = None
    error_message: str | None = None
