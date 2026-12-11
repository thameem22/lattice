from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.run import Run, StepRun
from app.persistence.ids import new_id


class RunRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_run(
        self,
        *,
        plan_id: str,
        created_by: str,
        input_payload: dict | None,
        steps: list[dict],
    ) -> Run:
        run = Run(
            id=new_id("run"),
            plan_id=plan_id,
            status="pending",
            input_payload=input_payload,
            created_by=created_by,
        )
        for s in steps:
            run.steps.append(
                StepRun(
                    id=new_id("step"),
                    step_key=s["step_key"],
                    step_type=s["step_type"],
                    status="pending",
                    lease_name=s.get("lease_name"),
                    max_attempts=s.get("max_attempts", 1),
                )
            )
        self.db.add(run)
        await self.db.flush()
        await self.db.refresh(run)
        return run

    async def get(self, run_id: str) -> Run | None:
        stmt = (
            select(Run)
            .where(Run.id == run_id)
            .options(selectinload(Run.steps))
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_step(self, step_id: str) -> StepRun | None:
        return await self.db.get(StepRun, step_id)

    async def list_steps_by_status(self, status: str, *, limit: int = 100) -> list[StepRun]:
        stmt = (
            select(StepRun)
            .where(StepRun.status == status)
            .order_by(StepRun.created_at)
            .limit(limit)
        )
        return list((await self.db.execute(stmt)).scalars().all())
