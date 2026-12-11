from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth import CurrentUser, get_current_user
from app.core.exceptions import NotFoundError
from app.database import get_db
from app.persistence.plan_repo import PlanRepository
from app.schemas.api import PlanRead, PlanRegister
from app.services.engine_service import register_plan

router = APIRouter(prefix="/api/v1/plans", tags=["plans"])


@router.post("", response_model=PlanRead, status_code=201)
async def create_plan(
    body: PlanRegister,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> PlanRead:
    row = await register_plan(db, raw_yaml=body.yaml, created_by=user.sub)
    await db.commit()
    return PlanRead.model_validate(row)


@router.get("", response_model=list[PlanRead])
async def list_plans(
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> list[PlanRead]:
    _ = user
    rows = await PlanRepository(db).list_plans()
    return [PlanRead.model_validate(r) for r in rows]


@router.get("/{plan_id}", response_model=PlanRead)
async def get_plan(
    plan_id: str,
    db: AsyncSession = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> PlanRead:
    _ = user
    row = await PlanRepository(db).get(plan_id)
    if row is None:
        raise NotFoundError("Plan not found.", error_code="plan_not_found")
    return PlanRead.model_validate(row)
