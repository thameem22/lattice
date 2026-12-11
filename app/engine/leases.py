from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.exceptions import ConflictError
from app.models.lease import Lease
from app.persistence.ids import new_id


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    """Normalize DB datetimes (SQLite may return naive) for comparison."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


async def acquire_lease(
    db: AsyncSession,
    *,
    name: str,
    run_id: str,
    step_id: str,
    worker_id: str,
) -> Lease:
    """Acquire a named exclusive lease, or reclaim if expired."""
    stmt = select(Lease).where(Lease.name == name)
    lease = (await db.execute(stmt)).scalar_one_or_none()
    now = _now()
    ttl = timedelta(seconds=settings.lease_ttl_seconds)
    fence = secrets.token_hex(16)

    if lease is None:
        lease = Lease(
            id=new_id("lease"),
            name=name,
            holder_run_id=run_id,
            holder_step_id=step_id,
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
        lease.holder_run_id != run_id or lease.holder_step_id != step_id
    ):
        raise ConflictError(
            f"Lease '{name}' is held by another step.",
            error_code="lease_held",
            details={
                "holder_run_id": lease.holder_run_id,
                "holder_step_id": lease.holder_step_id,
            },
        )

    lease.holder_run_id = run_id
    lease.holder_step_id = step_id
    lease.holder_worker_id = worker_id
    lease.fence_token = fence
    lease.expires_at = now + ttl
    await db.flush()
    return lease


async def heartbeat_lease(
    db: AsyncSession, *, name: str, fence_token: str, worker_id: str
) -> Lease:
    stmt = select(Lease).where(Lease.name == name)
    lease = (await db.execute(stmt)).scalar_one_or_none()
    if lease is None or lease.fence_token != fence_token:
        raise ConflictError("Lease fence invalid.", error_code="lease_fence")
    if lease.holder_worker_id != worker_id:
        raise ConflictError("Lease not held by this worker.", error_code="lease_worker")
    lease.expires_at = _now() + timedelta(seconds=settings.lease_ttl_seconds)
    await db.flush()
    return lease


async def release_lease(
    db: AsyncSession, *, name: str, fence_token: str | None = None
) -> None:
    stmt = select(Lease).where(Lease.name == name)
    lease = (await db.execute(stmt)).scalar_one_or_none()
    if lease is None:
        return
    if fence_token and lease.fence_token and lease.fence_token != fence_token:
        raise ConflictError("Cannot release lease with wrong fence.", error_code="lease_fence")
    lease.holder_run_id = None
    lease.holder_step_id = None
    lease.holder_worker_id = None
    lease.fence_token = None
    lease.expires_at = None
    await db.flush()


async def is_lease_expired(db: AsyncSession, name: str | None) -> bool:
    if not name:
        return False
    stmt = select(Lease).where(Lease.name == name)
    lease = (await db.execute(stmt)).scalar_one_or_none()
    if lease is None or lease.expires_at is None:
        return False
    return _as_utc(lease.expires_at) <= _now()
