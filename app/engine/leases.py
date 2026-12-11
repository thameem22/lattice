from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import ConflictError
from app.models.lease import MutexLease
from app.persistence.ids import new_id


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


async def acquire_mutex(
    db: AsyncSession,
    *,
    name: str,
    run_id: str,
    activity_id: str,
    worker_id: str,
) -> MutexLease:
    stmt = select(MutexLease).where(MutexLease.name == name)
    lease = (await db.execute(stmt)).scalar_one_or_none()
    now = _now()
    ttl = timedelta(seconds=settings.lease_ttl_seconds)
    fence = secrets.token_hex(16)

    if lease is None:
        lease = MutexLease(
            id=new_id("mutex"),
            name=name,
            holder_run_id=run_id,
            holder_activity_id=activity_id,
            holder_worker_id=worker_id,
            fence_token=fence,
            expires_at=now + ttl,
        )
        db.add(lease)
        await db.flush()
        return lease

    held = (
        lease.holder_run_id is not None
        and lease.expires_at is not None
        and _as_utc(lease.expires_at) > now
    )
    if held and (
        lease.holder_run_id != run_id or lease.holder_activity_id != activity_id
    ):
        raise ConflictError(
            f"Mutex '{name}' is held.",
            error_code="mutex_held",
            details={
                "holder_run_id": lease.holder_run_id,
                "holder_activity_id": lease.holder_activity_id,
            },
        )

    lease.holder_run_id = run_id
    lease.holder_activity_id = activity_id
    lease.holder_worker_id = worker_id
    lease.fence_token = fence
    lease.expires_at = now + ttl
    await db.flush()
    return lease


async def release_mutex(db: AsyncSession, *, name: str, fence_token: str | None = None) -> None:
    stmt = select(MutexLease).where(MutexLease.name == name)
    lease = (await db.execute(stmt)).scalar_one_or_none()
    if lease is None:
        return
    if fence_token and lease.fence_token and lease.fence_token != fence_token:
        raise ConflictError("Cannot release mutex with wrong fence.", error_code="mutex_fence")
    lease.holder_run_id = None
    lease.holder_activity_id = None
    lease.holder_worker_id = None
    lease.fence_token = None
    lease.expires_at = None
    await db.flush()
