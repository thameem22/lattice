from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.event import ActivityEvent
from app.models.workflow import ActivityRun, WorkflowDefinition, WorkflowRun
from app.persistence.ids import new_id
from app.workflows.parser import ParsedWorkflow


class WorkflowRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create_definition(
        self, parsed: ParsedWorkflow, *, created_by: str
    ) -> WorkflowDefinition:
        row = WorkflowDefinition(
            id=new_id("wf"),
            name=parsed.name,
            version=parsed.version,
            description=parsed.description,
            graph=parsed.to_graph(),
            raw_yaml=parsed.raw_yaml,
            created_by=created_by,
        )
        self.db.add(row)
        await self.db.flush()
        await self.db.refresh(row)
        return row

    async def get_definition(self, workflow_id: str) -> WorkflowDefinition | None:
        return await self.db.get(WorkflowDefinition, workflow_id)

    async def get_definition_by_name_version(
        self, name: str, version: int
    ) -> WorkflowDefinition | None:
        stmt = select(WorkflowDefinition).where(
            WorkflowDefinition.name == name, WorkflowDefinition.version == version
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_definitions(self) -> list[WorkflowDefinition]:
        stmt = select(WorkflowDefinition).order_by(
            WorkflowDefinition.name, WorkflowDefinition.version
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_run_by_idempotency(self, key: str) -> WorkflowRun | None:
        stmt = (
            select(WorkflowRun)
            .where(WorkflowRun.idempotency_key == key)
            .options(selectinload(WorkflowRun.activities))
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def create_run(
        self,
        *,
        workflow_id: str,
        created_by: str,
        input_payload: dict[str, Any] | None,
        idempotency_key: str | None,
        activities: list[dict[str, Any]],
    ) -> WorkflowRun:
        run = WorkflowRun(
            id=new_id("run"),
            workflow_id=workflow_id,
            status="pending",
            input_payload=input_payload,
            context_payload={},
            idempotency_key=idempotency_key,
            created_by=created_by,
        )
        for a in activities:
            run.activities.append(
                ActivityRun(
                    id=new_id("act"),
                    activity_key=a["activity_key"],
                    activity_type=a["activity_type"],
                    status="pending",
                    config=a.get("config"),
                    max_attempts=a.get("max_attempts", 1),
                    mutex_name=a.get("mutex_name"),
                )
            )
        self.db.add(run)
        await self.db.flush()
        await self.db.refresh(run)
        return run

    async def get_run(self, run_id: str) -> WorkflowRun | None:
        stmt = (
            select(WorkflowRun)
            .where(WorkflowRun.id == run_id)
            .options(selectinload(WorkflowRun.activities))
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def get_activity(self, activity_id: str) -> ActivityRun | None:
        return await self.db.get(ActivityRun, activity_id)

    async def append_event(
        self,
        *,
        workflow_run_id: str,
        activity_id: str,
        activity_key: str,
        from_status: str | None,
        to_status: str,
        payload: dict[str, Any] | None = None,
    ) -> ActivityEvent:
        ev = ActivityEvent(
            workflow_run_id=workflow_run_id,
            activity_id=activity_id,
            activity_key=activity_key,
            from_status=from_status,
            to_status=to_status,
            payload=payload,
        )
        self.db.add(ev)
        await self.db.flush()
        return ev
