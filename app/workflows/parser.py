from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import yaml

from app.activities.validators import validate_activity_body
from app.core.exceptions import ValidationError


@dataclass
class ParsedActivity:
    key: str
    type: str
    next: list[str] = field(default_factory=list)
    command: list[str] | None = None
    seconds: int | None = None
    assert_expr: str | None = None
    lock: str | None = None
    then: str | None = None
    branches: list[str] = field(default_factory=list)
    children: list[str] = field(default_factory=list)
    max_attempts: int = 1
    max_parallel: int = 10
    # http / switch / set
    method: str | None = None
    url: str | None = None
    headers: dict[str, Any] | None = None
    body: str | None = None
    json_body: dict[str, Any] | None = None
    expect_status: int | None = None
    match: str | None = None
    cases: dict[str, str] = field(default_factory=dict)
    default: str | None = None
    vars: dict[str, Any] = field(default_factory=dict)
    cwd: str | None = None
    env: dict[str, Any] | None = None
    timeout_seconds: int | None = None
    message: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    def to_graph_node(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "type": self.type,
            "next": self.next,
            "command": self.command,
            "cwd": self.cwd,
            "env": self.env,
            "timeout_seconds": self.timeout_seconds,
            "seconds": self.seconds,
            "assert": self.assert_expr,
            "message": self.message,
            "lock": self.lock,
            "then": self.then,
            "branches": self.branches,
            "children": self.children,
            "max_attempts": self.max_attempts,
            "max_parallel": self.max_parallel,
            "method": self.method,
            "url": self.url,
            "headers": self.headers,
            "body": self.body,
            "json": self.json_body,
            "expect_status": self.expect_status,
            "match": self.match,
            "cases": self.cases,
            "default": self.default,
            "vars": self.vars,
        }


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
            "activities": {k: a.to_graph_node() for k, a in self.activities.items()},
        }


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(x) for x in value]
    raise ValidationError("Expected string or list of strings.", error_code="bad_yaml")


def _parse_activity(key: str, body: dict[str, Any], activities: dict[str, ParsedActivity]) -> None:
    if key in activities:
        return

    # Expand nested retry.activity before validation snapshot
    body = dict(body)
    nested = body.get("activity")
    then = body.get("then")
    if body.get("type") == "retry" and isinstance(nested, dict) and not then:
        child_key = f"{key}__body"
        _parse_activity(child_key, nested, activities)
        body["then"] = child_key
        then = child_key

    definition = validate_activity_body(key, body)

    cases_raw = body.get("cases") or {}
    cases = {str(k): str(v) for k, v in cases_raw.items()} if isinstance(cases_raw, dict) else {}

    command = body.get("command")
    activities[key] = ParsedActivity(
        key=key,
        type=definition.type,
        next=_as_str_list(body.get("next")),
        command=[str(c) for c in command] if isinstance(command, list) else None,
        cwd=str(body["cwd"]) if body.get("cwd") else None,
        env=body.get("env") if isinstance(body.get("env"), dict) else None,
        timeout_seconds=int(body["timeout_seconds"]) if body.get("timeout_seconds") is not None else None,
        seconds=int(body["seconds"]) if body.get("seconds") is not None else None,
        assert_expr=str(body["assert"]) if body.get("assert") else None,
        message=str(body["message"]) if body.get("message") else None,
        lock=str(body["lock"]) if body.get("lock") else None,
        then=str(then) if then else None,
        branches=_as_str_list(body.get("branches")),
        children=_as_str_list(body.get("children")),
        max_attempts=max(1, int(body.get("max_attempts") or (3 if definition.type == "retry" else 1))),
        max_parallel=int(body.get("max_parallel") or 10),
        method=str(body.get("method") or "GET").upper() if definition.type == "http" else None,
        url=str(body["url"]) if body.get("url") else None,
        headers=body.get("headers") if isinstance(body.get("headers"), dict) else None,
        body=str(body["body"]) if body.get("body") is not None else None,
        json_body=body.get("json") if isinstance(body.get("json"), dict) else None,
        expect_status=int(body["expect_status"]) if body.get("expect_status") is not None else None,
        match=str(body["match"]) if body.get("match") else None,
        cases=cases,
        default=str(body["default"]) if body.get("default") else None,
        vars=dict(body.get("vars") or {}) if isinstance(body.get("vars"), dict) else {},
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

    for a in list(activities.values()):
        refs = list(a.next) + list(a.branches) + list(a.children) + list(a.cases.values())
        if a.then:
            refs.append(a.then)
        if a.default:
            refs.append(a.default)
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
