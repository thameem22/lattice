from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.plan import PlanDefinition
from app.persistence.ids import new_id
from app.plans.parser import ParsedPlan


class PlanRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def create(self, parsed: ParsedPlan, *, created_by: str) -> PlanDefinition:
        row = PlanDefinition(
            id=new_id("plan"),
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

    async def get(self, plan_id: str) -> PlanDefinition | None:
        return await self.db.get(PlanDefinition, plan_id)

    async def get_by_name_version(self, name: str, version: int) -> PlanDefinition | None:
        stmt = select(PlanDefinition).where(
            PlanDefinition.name == name, PlanDefinition.version == version
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_plans(self) -> list[PlanDefinition]:
        stmt = select(PlanDefinition).order_by(PlanDefinition.name, PlanDefinition.version)
        return list((await self.db.execute(stmt)).scalars().all())
