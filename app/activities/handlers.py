from __future__ import annotations

from typing import Any

from app.activities.types import ENGINE_CONTROL, WORKER_EXECUTED, ActivityType


def is_worker_activity(activity_type: str) -> bool:
    return activity_type in WORKER_EXECUTED


def is_control_activity(activity_type: str) -> bool:
    return activity_type in ENGINE_CONTROL


def worker_claim_payload(activity_type: str, config: dict[str, Any] | None) -> dict[str, Any]:
    """Shape returned to workers on claim so they know how to execute."""
    cfg = config or {}
    if activity_type == ActivityType.SCRIPT.value:
        return {
            "kind": "script",
            "command": cfg.get("command") or [],
            "cwd": cfg.get("cwd"),
            "env": cfg.get("env") or {},
            "timeout_seconds": cfg.get("timeout_seconds", 3600),
        }
    if activity_type == ActivityType.SLEEP.value:
        return {
            "kind": "sleep",
            "seconds": int(cfg.get("seconds") or 0),
        }
    if activity_type == ActivityType.TEST.value:
        return {
            "kind": "test",
            "assert": cfg.get("assert"),
            "message": cfg.get("message"),
        }
    if activity_type == ActivityType.HTTP.value:
        return {
            "kind": "http",
            "method": str(cfg.get("method") or "GET").upper(),
            "url": cfg.get("url"),
            "headers": cfg.get("headers") or {},
            "body": cfg.get("body"),
            "json": cfg.get("json"),
            "expect_status": cfg.get("expect_status"),
            "timeout_seconds": cfg.get("timeout_seconds", 30),
        }
    return {"kind": activity_type, "config": cfg}


def resolve_switch_target(
    *,
    match: str,
    cases: dict[str, Any],
    default: str | None,
    input_payload: dict[str, Any] | None,
    context: dict[str, Any] | None,
) -> str | None:
    """Resolve which activity a switch should queue.

    Supports `input.foo` and `vars.bar` style paths; otherwise treats `match` as a literal
    compared against case keys.
    """
    value = _lookup_path(match, input_payload=input_payload, context=context)
    if value is None and not match.startswith(("input.", "vars.")):
        value = match
    key = "" if value is None else str(value)
    if key in cases:
        return str(cases[key])
    # also try raw YAML non-string keys coerced
    for case_key, target in cases.items():
        if str(case_key) == key:
            return str(target)
    return default


def _lookup_path(
    path: str,
    *,
    input_payload: dict[str, Any] | None,
    context: dict[str, Any] | None,
) -> Any:
    if path.startswith("input."):
        return _dig(input_payload or {}, path[len("input.") :].split("."))
    if path.startswith("vars."):
        return _dig(context or {}, path[len("vars.") :].split("."))
    if path == "input":
        return input_payload
    if path == "vars":
        return context
    return None


def _dig(data: dict[str, Any], parts: list[str]) -> Any:
    cur: Any = data
    for part in parts:
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def merge_vars(
    existing: dict[str, Any] | None, new_vars: dict[str, Any]
) -> dict[str, Any]:
    merged = dict(existing or {})
    merged.update(new_vars)
    return merged


def build_activity_config_snapshot(spec: dict[str, Any]) -> dict[str, Any]:
    """Persist a normalized config blob onto ActivityRun.config."""
    return {
        "command": spec.get("command"),
        "cwd": spec.get("cwd"),
        "env": spec.get("env"),
        "timeout_seconds": spec.get("timeout_seconds"),
        "seconds": spec.get("seconds"),
        "assert": spec.get("assert"),
        "message": spec.get("message"),
        "lock": spec.get("lock"),
        "then": spec.get("then"),
        "branches": spec.get("branches") or [],
        "children": spec.get("children") or [],
        "next": spec.get("next") or [],
        "max_parallel": spec.get("max_parallel", 10),
        "method": spec.get("method"),
        "url": spec.get("url"),
        "headers": spec.get("headers"),
        "body": spec.get("body"),
        "json": spec.get("json"),
        "expect_status": spec.get("expect_status"),
        "match": spec.get("match"),
        "cases": spec.get("cases") or {},
        "default": spec.get("default"),
        "vars": spec.get("vars") or {},
    }
