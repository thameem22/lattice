from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.replay import ReplayEvent
from app.models.transition import Transition


class EventRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def append_replay(
        self, *, run_id: str, event_type: str, payload: dict[str, Any] | None = None
    ) -> ReplayEvent:
        ev = ReplayEvent(run_id=run_id, event_type=event_type, payload=payload)
        self.db.add(ev)
        await self.db.flush()
        await self.db.refresh(ev)
        return ev

    async def replay_since(self, run_id: str, after_id: int) -> list[ReplayEvent]:
        stmt = (
            select(ReplayEvent)
            .where(ReplayEvent.run_id == run_id, ReplayEvent.id > after_id)
            .order_by(ReplayEvent.id)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def append_transition(
        self,
        *,
        run_id: str,
        step_id: str,
        step_key: str,
        from_status: str | None,
        to_status: str,
        seq: int,
    ) -> Transition:
        tr = Transition(
            run_id=run_id,
            step_id=step_id,
            step_key=step_key,
            from_status=from_status,
            to_status=to_status,
            seq=seq,
        )
        self.db.add(tr)
        await self.db.flush()
        return tr
