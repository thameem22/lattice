from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import AsyncIterator

os.environ["TESTING"] = "true"
os.environ["DEV_AUTH_ENABLED"] = "false"
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("BASE_URL", "http://localhost:8000")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.auth import CurrentUser
from app.database import Base, get_db

SIMPLE_YAML = """
name: simple-pipeline
version: 1
entry: build
activities:
  build:
    type: script
    command: ["echo", "build"]
    next: [wait]
  wait:
    type: sleep
    seconds: 1
    next: [check]
  check:
    type: test
    assert: "true"
"""

PARALLEL_YAML = """
name: parallel-demo
version: 1
entry: fanout
activities:
  fanout:
    type: parallel
    branches: [a, b]
    next: [join_done]
  a:
    type: script
    command: ["echo", "a"]
  b:
    type: script
    command: ["echo", "b"]
  join_done:
    type: script
    command: ["echo", "done"]
"""

MUTEX_YAML = """
name: mutex-demo
version: 1
entry: lockstep
activities:
  lockstep:
    type: mutex
    lock: shared
    then: work
  work:
    type: script
    command: ["echo", "work"]
"""


@pytest_asyncio.fixture
async def engine():
    import app.models  # noqa: F401

    from app.config import get_settings

    get_settings.cache_clear()

    eng = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def session_factory(engine):
    return async_sessionmaker(bind=engine, expire_on_commit=False, class_=AsyncSession)


@pytest.fixture
def operator() -> CurrentUser:
    return CurrentUser(sub="operator-1", name="Operator")


@pytest_asyncio.fixture
async def client(session_factory, operator) -> AsyncIterator[AsyncClient]:
    from app.main import app

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.state._auth_override = lambda _req, _cred: operator

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()
    if hasattr(app.state, "_auth_override"):
        delattr(app.state, "_auth_override")


async def drive_queued_workers(client: AsyncClient, run_id: str, worker_id: str = "w1") -> None:
    """Claim+succeed every queued worker activity until none left (bounded)."""
    for _ in range(50):
        run = (await client.get(f"/api/v1/runs/{run_id}")).json()
        queued = [
            a
            for a in run["activities"]
            if a["status"] == "queued"
            and a["activity_type"] in {"script", "sleep", "test", "http"}
        ]
        if not queued:
            return
        for act in queued:
            claim = await client.post(
                f"/api/v1/activities/{act['id']}/claim",
                json={"worker_id": worker_id},
            )
            assert claim.status_code == 200, claim.text
            token = claim.json()["attempt_token"]
            rep = await client.post(
                f"/api/v1/activities/{act['id']}/report",
                json={
                    "worker_id": worker_id,
                    "attempt_token": token,
                    "seq": 1,
                    "outcome": "succeeded",
                    "output": {"ok": True},
                },
            )
            assert rep.status_code == 200, rep.text
