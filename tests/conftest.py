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


SEQUENTIAL_YAML = """
name: sequential-demo
version: 1
entry: prepare
steps:
  prepare:
    type: run
    next: [finish]
  finish:
    type: exclusive
    lease: demo-lock
    next: []
"""
