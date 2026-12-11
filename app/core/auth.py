from __future__ import annotations

from dataclasses import dataclass

from fastapi import Header, Request

from app.config import settings
from app.core.exceptions import UnauthorizedError


@dataclass
class CurrentUser:
    sub: str
    name: str | None = None


async def get_current_user(
    request: Request,
    x_user_sub: str | None = Header(default=None, alias="X-User-Sub"),
    x_user_name: str | None = Header(default=None, alias="X-User-Name"),
) -> CurrentUser:
    override = getattr(request.app.state, "_auth_override", None)
    if override is not None:
        return override(request, None)

    if settings.dev_auth_enabled:
        return CurrentUser(sub=settings.dev_auth_sub, name=settings.dev_auth_name or None)

    if x_user_sub:
        return CurrentUser(sub=x_user_sub, name=x_user_name)

    raise UnauthorizedError("Missing identity. Pass X-User-Sub or enable DEV_AUTH_ENABLED.")
