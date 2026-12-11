from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.core.exceptions import register_exception_handlers
from app.routers import health, workflows

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.dev_auth_enabled:
        logger.warning(
            "DEV_AUTH_ENABLED is true: requests run as the configured dev user."
        )
    try:
        yield
    finally:
        from app.database import dispose_engine

        await dispose_engine()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Lattice",
        description=(
            "Durable workflow runner. YAML workflows with typed activities "
            "(script, sleep, test, retry, parallel, mutex, sequence). "
            "Workers claim and report status; query workflow and activity status via API."
        ),
        version="0.2.0",
        lifespan=lifespan,
        docs_url="/docs" if settings.enable_openapi else None,
        redoc_url="/redoc" if settings.enable_openapi else None,
    )
    origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(workflows.router)
    return app


app = create_app()
