from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import CurrentUser, get_current_user
from app.core.exceptions import NotFoundError
from app.database import get_db
from app.persistence.workflow_repo import WorkflowRepository
from app.schemas.api import (
    ActivityCatalogItem,
    ActivityRead,
    ClaimRequest,
    ClaimResponse,
    ReportRequest,
    WorkflowDefRead,
    WorkflowRegister,
    WorkflowRunRead,
    WorkflowStart,
    WorkflowStatusRead,
)
from app.activities.docs import full_documentation_bundle
from app.activities.handlers import worker_claim_payload
from app.activities.registry import catalog
from app.services.workflow_service import (
    claim_activity,
    register_workflow,
    report_activity,
    start_workflow,
    workflow_status_summary,
)

router = APIRouter(prefix="/api/v1", tags=["workflows"])


@router.get("/activity-types", response_model=list[ActivityCatalogItem])
async def list_activity_catalog(
    user: CurrentUser = Depends(get_current_user),
) -> list[ActivityCatalogItem]:
    """Return the ten typed activities used to author workflow YAML."""
    _ = user
    return [ActivityCatalogItem.model_validate(item) for item in catalog()]


@router.get("/activity-types/docs")
async def activity_docs(
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    """Cheatsheet + markdown catalog for YAML authors."""
    _ = user
    return full_documentation_bundle()


@router.post("/workflows", response_model=WorkflowDefRead, status_code=201)
async def create_workflow_def(
    body: WorkflowRegister,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> WorkflowDefRead:
    row = await register_workflow(db, raw_yaml=body.yaml, created_by=user.sub)
    await db.commit()
    return WorkflowDefRead.model_validate(row)


@router.get("/workflows", response_model=list[WorkflowDefRead])
async def list_workflow_defs(
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> list[WorkflowDefRead]:
    _ = user
    rows = await WorkflowRepository(db).list_definitions()
    return [WorkflowDefRead.model_validate(r) for r in rows]


@router.get("/workflows/{workflow_id}", response_model=WorkflowDefRead)
async def get_workflow_def(
    workflow_id: str,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> WorkflowDefRead:
    _ = user
    row = await WorkflowRepository(db).get_definition(workflow_id)
    if row is None:
        raise NotFoundError("Workflow not found.", error_code="workflow_not_found")
    return WorkflowDefRead.model_validate(row)


@router.post("/runs", response_model=WorkflowRunRead, status_code=201)
async def start_run(
    body: WorkflowStart,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> WorkflowRunRead:
    run = await start_workflow(
        db,
        workflow_id=body.workflow_id,
        created_by=user.sub,
        input_payload=body.input,
        idempotency_key=body.idempotency_key,
    )
    await db.commit()
    return WorkflowRunRead.model_validate(run)


@router.get("/runs/{run_id}", response_model=WorkflowRunRead)
async def get_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> WorkflowRunRead:
    _ = user
    run = await WorkflowRepository(db).get_run(run_id)
    if run is None:
        raise NotFoundError("Run not found.", error_code="run_not_found")
    return WorkflowRunRead.model_validate(run)


@router.get("/runs/{run_id}/status", response_model=WorkflowStatusRead)
async def get_run_status(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> WorkflowStatusRead:
    _ = user
    run = await WorkflowRepository(db).get_run(run_id)
    if run is None:
        raise NotFoundError("Run not found.", error_code="run_not_found")
    return WorkflowStatusRead.model_validate(workflow_status_summary(run))


@router.get("/runs/{run_id}/activities", response_model=list[ActivityRead])
async def list_run_activities(
    run_id: str,
    status: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> list[ActivityRead]:
    _ = user
    run = await WorkflowRepository(db).get_run(run_id)
    if run is None:
        raise NotFoundError("Run not found.", error_code="run_not_found")
    acts = run.activities
    if status:
        acts = [a for a in acts if a.status == status]
    return [ActivityRead.model_validate(a) for a in acts]


@router.get("/activities/{activity_id}", response_model=ActivityRead)
async def get_activity(
    activity_id: str,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> ActivityRead:
    _ = user
    act = await WorkflowRepository(db).get_activity(activity_id)
    if act is None:
        raise NotFoundError("Activity not found.", error_code="activity_not_found")
    return ActivityRead.model_validate(act)


@router.post("/activities/{activity_id}/claim", response_model=ClaimResponse)
async def claim(
    activity_id: str,
    body: ClaimRequest,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> ClaimResponse:
    _ = user
    act = await claim_activity(db, activity_id=activity_id, worker_id=body.worker_id)
    await db.commit()
    assert act.attempt_token
    return ClaimResponse(
        activity=ActivityRead.model_validate(act),
        attempt_token=act.attempt_token,
        execution=worker_claim_payload(act.activity_type, act.config),
    )


@router.post("/activities/{activity_id}/report", response_model=ActivityRead)
async def report(
    activity_id: str,
    body: ReportRequest,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> ActivityRead:
    _ = user
    act = await report_activity(
        db,
        activity_id=activity_id,
        worker_id=body.worker_id,
        attempt_token=body.attempt_token,
        seq=body.seq,
        outcome=body.outcome,
        output=body.output,
        error_message=body.error_message,
    )
    await db.commit()
    return ActivityRead.model_validate(act)
