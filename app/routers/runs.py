from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import CurrentUser, get_current_user
from app.core.exceptions import NotFoundError
from app.database import get_db
from app.persistence.run_repo import RunRepository
from app.schemas.api import (
    ClaimRequest,
    ClaimResponse,
    ReportRequest,
    RunCreate,
    RunRead,
    StepRead,
)
from app.services.engine_service import claim_step, report_step, start_run

router = APIRouter(prefix="/api/v1", tags=["runs"])


@router.post("/runs", response_model=RunRead, status_code=201)
async def create_run(
    body: RunCreate,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> RunRead:
    run = await start_run(
        db, plan_id=body.plan_id, created_by=user.sub, input_payload=body.input
    )
    await db.commit()
    return RunRead.model_validate(run)


@router.get("/runs/{run_id}", response_model=RunRead)
async def get_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> RunRead:
    _ = user
    run = await RunRepository(db).get(run_id)
    if run is None:
        raise NotFoundError("Run not found.", error_code="run_not_found")
    return RunRead.model_validate(run)


@router.post("/steps/{step_id}/claim", response_model=ClaimResponse)
async def claim(
    step_id: str,
    body: ClaimRequest,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> ClaimResponse:
    _ = user
    step = await claim_step(db, step_id=step_id, worker_id=body.worker_id)
    await db.commit()
    assert step.fence_token
    return ClaimResponse(step=StepRead.model_validate(step), fence_token=step.fence_token)


@router.post("/steps/{step_id}/report", response_model=StepRead)
async def report(
    step_id: str,
    body: ReportRequest,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> StepRead:
    _ = user
    step = await report_step(
        db,
        step_id=step_id,
        worker_id=body.worker_id,
        fence_token=body.fence_token,
        seq=body.seq,
        to_status=body.status,
        output=body.output,
        error_message=body.error_message,
    )
    await db.commit()
    return StepRead.model_validate(step)
