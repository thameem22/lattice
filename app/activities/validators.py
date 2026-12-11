from __future__ import annotations

from typing import Any

from app.activities.fields import ActivityDefinition, FieldSpec
from app.activities.registry import get_definition
from app.config import settings
from app.core.exceptions import ValidationError


def _expect_list(value: Any, *, field: str, key: str) -> list:
    if not isinstance(value, list):
        raise ValidationError(
            f"Activity '{key}' field '{field}' must be a list.",
            error_code="bad_field",
            details={"activity": key, "field": field},
        )
    return value


def _expect_dict(value: Any, *, field: str, key: str) -> dict:
    if not isinstance(value, dict):
        raise ValidationError(
            f"Activity '{key}' field '{field}' must be a mapping.",
            error_code="bad_field",
            details={"activity": key, "field": field},
        )
    return value


def _expect_str(value: Any, *, field: str, key: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValidationError(
            f"Activity '{key}' field '{field}' must be a non-empty string.",
            error_code="bad_field",
            details={"activity": key, "field": field},
        )
    return value


def _expect_int(
    value: Any, *, field: str, key: str, spec: FieldSpec
) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(
            f"Activity '{key}' field '{field}' must be an integer.",
            error_code="bad_field",
            details={"activity": key, "field": field},
        ) from exc
    if spec.min_value is not None and number < spec.min_value:
        raise ValidationError(
            f"Activity '{key}' field '{field}' must be >= {spec.min_value}.",
            error_code="bad_field",
        )
    if spec.max_value is not None and number > spec.max_value:
        raise ValidationError(
            f"Activity '{key}' field '{field}' must be <= {spec.max_value}.",
            error_code="bad_field",
        )
    return number


def validate_activity_body(key: str, body: dict[str, Any]) -> ActivityDefinition:
    """Validate one activity mapping against its catalog definition."""
    act_type = body.get("type")
    if not act_type or not isinstance(act_type, str):
        raise ValidationError(
            f"Activity '{key}' requires string 'type'.",
            error_code="bad_activity_type",
        )
    definition = get_definition(act_type)

    for spec in definition.fields:
        if spec.name == "type":
            continue
        present = spec.name in body and body[spec.name] is not None
        if spec.required and not present:
            # retry allows then XOR activity
            if definition.type == "retry" and spec.name == "then":
                if body.get("activity"):
                    continue
            raise ValidationError(
                f"Activity '{key}' (type={definition.type}) missing required "
                f"field '{spec.name}'.",
                error_code="missing_field",
                details={"activity": key, "field": spec.name},
            )
        if not present:
            continue
        value = body[spec.name]
        if spec.kind in {"string", "activity_ref"}:
            _expect_str(value, field=spec.name, key=key)
        elif spec.kind == "int":
            _expect_int(value, field=spec.name, key=key, spec=spec)
        elif spec.kind == "bool":
            if not isinstance(value, bool):
                raise ValidationError(
                    f"Activity '{key}' field '{spec.name}' must be a boolean.",
                    error_code="bad_field",
                )
        elif spec.kind in {"string_list", "activity_ref_list", "command"}:
            items = _expect_list(value, field=spec.name, key=key)
            if spec.kind == "command" and not items:
                raise ValidationError(
                    f"Activity '{key}' command must be a non-empty list.",
                    error_code="bad_field",
                )
            if spec.kind == "command" and not all(isinstance(x, (str, int, float)) for x in items):
                raise ValidationError(
                    f"Activity '{key}' command entries must be scalars.",
                    error_code="bad_field",
                )
            if spec.kind == "activity_ref_list" and not all(isinstance(x, str) for x in items):
                raise ValidationError(
                    f"Activity '{key}' field '{spec.name}' must be a list of strings.",
                    error_code="bad_field",
                )
        elif spec.kind in {"object", "vars", "cases"}:
            _expect_dict(value, field=spec.name, key=key)
        else:
            raise ValidationError(
                f"Internal: unsupported field kind {spec.kind}",
                error_code="internal",
            )

    # Cross-field rules
    if definition.type == "parallel":
        branches = body.get("branches") or []
        if not branches:
            raise ValidationError(
                f"parallel '{key}' requires non-empty branches.",
                error_code="bad_parallel",
            )
        max_parallel = int(body.get("max_parallel") or settings.max_fork_width)
        if len(branches) > max_parallel:
            raise ValidationError(
                f"parallel '{key}' has {len(branches)} branches; max is {max_parallel}.",
                error_code="parallel_too_wide",
            )
        if len(branches) > settings.max_fork_width:
            raise ValidationError(
                f"parallel '{key}' exceeds platform max {settings.max_fork_width}.",
                error_code="parallel_too_wide",
            )

    if definition.type == "sequence":
        children = body.get("children") or []
        if not children:
            raise ValidationError(
                f"sequence '{key}' requires non-empty children.",
                error_code="bad_sequence",
            )

    if definition.type == "retry":
        if not body.get("then") and not body.get("activity"):
            raise ValidationError(
                f"retry '{key}' requires then or activity.",
                error_code="bad_retry",
            )

    if definition.type == "http":
        method = str(body.get("method") or "GET").upper()
        if method not in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"}:
            raise ValidationError(
                f"http '{key}' has unsupported method '{method}'.",
                error_code="bad_http_method",
            )
        if body.get("body") is not None and body.get("json") is not None:
            raise ValidationError(
                f"http '{key}' cannot set both body and json.",
                error_code="bad_http_body",
            )

    if definition.type == "switch":
        cases = body.get("cases") or {}
        if not cases:
            raise ValidationError(
                f"switch '{key}' requires non-empty cases.",
                error_code="bad_switch",
            )
        for case_key, target in cases.items():
            if not isinstance(case_key, (str, int, bool)) or not isinstance(target, str):
                raise ValidationError(
                    f"switch '{key}' cases must map scalars to activity keys.",
                    error_code="bad_switch",
                )

    if definition.type == "set":
        vars_map = body.get("vars") or {}
        if not vars_map:
            raise ValidationError(
                f"set '{key}' requires non-empty vars.",
                error_code="bad_set",
            )

    return definition


def collect_refs(body: dict[str, Any], definition: ActivityDefinition) -> list[str]:
    """Return activity keys referenced by this body (for dangling-ref checks)."""
    refs: list[str] = []
    nxt = body.get("next") or []
    if isinstance(nxt, str):
        refs.append(nxt)
    elif isinstance(nxt, list):
        refs.extend(str(x) for x in nxt)

    for name in ("then", "default"):
        if body.get(name):
            refs.append(str(body[name]))

    for name in ("branches", "children"):
        values = body.get(name) or []
        if isinstance(values, str):
            refs.append(values)
        elif isinstance(values, list):
            refs.extend(str(x) for x in values)

    if definition.type == "switch":
        cases = body.get("cases") or {}
        refs.extend(str(v) for v in cases.values())

    return refs
