from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import yaml

from app.config import settings
from app.core.exceptions import ValidationError

ACTIVITY_TYPES = {"script", "sleep", "test", "retry", "parallel", "mutex", "sequence"}


@dataclass
class ParsedActivity:
    key: str
    type: str
    next: list[str] = field(default_factory=list)
    # type-specific
    command: list[str] | None = None
    seconds: int | None = None
    assert_expr: str | None = None
    lock: str | None = None
    then: str | None = None
    branches: list[str] = field(default_factory=list)
    children: list[str] = field(default_factory=list)  # sequence
    max_attempts: int = 1
    max_parallel: int = 10
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedWorkflow:
    name: str
    version: int
    description: str | None
    entry: str
    activities: dict[str, ParsedActivity]
    raw_yaml: str

    def to_graph(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "entry": self.entry,
            "activities": {
                k: {
                    "key": a.key,
                    "type": a.type,
                    "next": a.next,
                    "command": a.command,
                    "seconds": a.seconds,
                    "assert": a.assert_expr,
                    "lock": a.lock,
                    "then": a.then,
                    "branches": a.branches,
                    "children": a.children,
                    "max_attempts": a.max_attempts,
                    "max_parallel": a.max_parallel,
                }
                for k, a in self.activities.items()
            },
        }


def _as_str_list(value: Any, *, field_name: str) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(x) for x in value]
    raise ValidationError(f"'{field_name}' must be a string or list.", error_code="bad_yaml")


def _parse_activity(key: str, body: dict[str, Any], activities: dict[str, ParsedActivity]) -> None:
    if key in activities:
        return
    act_type = str(body.get("type") or "script")
    if act_type not in ACTIVITY_TYPES:
        raise ValidationError(
            f"Unknown activity type '{act_type}' on '{key}'.",
            error_code="bad_activity_type",
        )

    # Expand nested retry.activity into a synthetic child key
    then = body.get("then")
    nested = body.get("activity")
    if act_type == "retry" and isinstance(nested, dict) and not then:
        child_key = f"{key}__body"
        _parse_activity(child_key, nested, activities)
        then = child_key

    nxt = _as_str_list(body.get("next"), field_name="next")
    branches = _as_str_list(body.get("branches"), field_name="branches")
    children = _as_str_list(body.get("children"), field_name="children")

    command = body.get("command")
    if command is not None and not isinstance(command, list):
        raise ValidationError(f"Activity '{key}' command must be a list.", error_code="bad_yaml")

    max_attempts = int(body.get("max_attempts") or 1)
    if act_type == "retry":
        max_attempts = max(max_attempts, int(body.get("max_attempts") or 3))

    max_parallel = int(body.get("max_parallel") or settings.max_fork_width)

    if act_type == "script" and not command:
        raise ValidationError(f"script '{key}' requires command.", error_code="bad_script")
    if act_type == "sleep" and body.get("seconds") is None:
        raise ValidationError(f"sleep '{key}' requires seconds.", error_code="bad_sleep")
    if act_type == "test" and not body.get("assert"):
        raise ValidationError(f"test '{key}' requires assert.", error_code="bad_test")
    if act_type == "mutex" and (not body.get("lock") or not then):
        raise ValidationError(
            f"mutex '{key}' requires lock and then.", error_code="bad_mutex"
        )
    if act_type == "retry" and not then:
        raise ValidationError(f"retry '{key}' requires then or activity.", error_code="bad_retry")
    if act_type == "parallel":
        if not branches:
            raise ValidationError(f"parallel '{key}' requires branches.", error_code="bad_parallel")
        if len(branches) > settings.max_fork_width:
            raise ValidationError(
                f"parallel '{key}' exceeds max {settings.max_fork_width} branches.",
                error_code="parallel_too_wide",
            )
    if act_type == "sequence" and not children:
        raise ValidationError(f"sequence '{key}' requires children.", error_code="bad_sequence")

    activities[key] = ParsedActivity(
        key=key,
        type=act_type,
        next=nxt,
        command=[str(c) for c in command] if command else None,
        seconds=int(body["seconds"]) if body.get("seconds") is not None else None,
        assert_expr=str(body["assert"]) if body.get("assert") else None,
        lock=str(body["lock"]) if body.get("lock") else None,
        then=str(then) if then else None,
        branches=branches,
        children=children,
        max_attempts=max(1, max_attempts),
        max_parallel=max_parallel,
        raw=body,
    )


def parse_workflow_yaml(raw: str) -> ParsedWorkflow:
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise ValidationError(f"Invalid YAML: {exc}", error_code="bad_yaml") from exc

    if not isinstance(data, dict):
        raise ValidationError("Workflow root must be a mapping.", error_code="bad_workflow")

    name = data.get("name")
    if not name or not isinstance(name, str):
        raise ValidationError("Workflow requires string 'name'.", error_code="bad_workflow")

    version = int(data.get("version") or 1)
    description = data.get("description")
    entry = data.get("entry")
    acts_raw = data.get("activities")
    if not entry or not isinstance(entry, str):
        raise ValidationError("Workflow requires string 'entry'.", error_code="bad_workflow")
    if not isinstance(acts_raw, dict) or not acts_raw:
        raise ValidationError("Workflow requires non-empty 'activities'.", error_code="bad_workflow")

    activities: dict[str, ParsedActivity] = {}
    for key, body in acts_raw.items():
        if not isinstance(body, dict):
            body = {}
        _parse_activity(str(key), body, activities)

    if entry not in activities:
        raise ValidationError(f"Entry '{entry}' is not defined.", error_code="bad_entry")

    # Referential integrity
    for a in list(activities.values()):
        refs = a.next + a.branches + a.children
        if a.then:
            refs.append(a.then)
        for ref in refs:
            if ref not in activities:
                raise ValidationError(
                    f"Activity '{a.key}' references unknown '{ref}'.",
                    error_code="dangling_ref",
                )

    return ParsedWorkflow(
        name=name,
        version=version,
        description=str(description) if description else None,
        entry=entry,
        activities=activities,
        raw_yaml=raw,
    )
