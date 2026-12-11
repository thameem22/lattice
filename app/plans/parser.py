from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import yaml

from app.config import settings
from app.core.exceptions import ValidationError

ALLOWED_TYPES = {"run", "fork", "join", "exclusive", "call"}


@dataclass
class ParsedStep:
    key: str
    type: str = "run"
    next: list[str] = field(default_factory=list)
    lease: str | None = None
    plan: str | None = None  # for call
    max_attempts: int = 1
    branches: list[str] = field(default_factory=list)  # for fork


@dataclass
class ParsedPlan:
    name: str
    version: int
    description: str | None
    entry: str
    steps: dict[str, ParsedStep]
    raw_yaml: str

    def to_graph(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "entry": self.entry,
            "steps": {
                k: {
                    "key": s.key,
                    "type": s.type,
                    "next": s.next,
                    "lease": s.lease,
                    "plan": s.plan,
                    "max_attempts": s.max_attempts,
                    "branches": s.branches,
                }
                for k, s in self.steps.items()
            },
        }


def parse_plan_yaml(raw: str) -> ParsedPlan:
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise ValidationError(f"Invalid YAML: {exc}", error_code="bad_yaml") from exc

    if not isinstance(data, dict):
        raise ValidationError("Plan root must be a mapping.", error_code="bad_plan")

    name = data.get("name")
    if not name or not isinstance(name, str):
        raise ValidationError("Plan requires string 'name'.", error_code="bad_plan")

    version = int(data.get("version") or 1)
    description = data.get("description")
    entry = data.get("entry")
    steps_raw = data.get("steps")
    if not entry or not isinstance(entry, str):
        raise ValidationError("Plan requires string 'entry'.", error_code="bad_plan")
    if not isinstance(steps_raw, dict) or not steps_raw:
        raise ValidationError("Plan requires non-empty 'steps' map.", error_code="bad_plan")

    steps: dict[str, ParsedStep] = {}
    for key, body in steps_raw.items():
        if not isinstance(body, dict):
            body = {}
        step_type = str(body.get("type") or "run")
        if step_type not in ALLOWED_TYPES:
            raise ValidationError(
                f"Unknown step type '{step_type}' on '{key}'.",
                error_code="bad_step_type",
            )
        nxt = body.get("next") or []
        if isinstance(nxt, str):
            nxt = [nxt]
        if not isinstance(nxt, list):
            raise ValidationError(f"Step '{key}' next must be list or string.", error_code="bad_plan")

        branches = body.get("branches") or []
        if isinstance(branches, str):
            branches = [branches]
        if step_type == "fork":
            if not branches:
                raise ValidationError(
                    f"Fork '{key}' requires branches.", error_code="bad_fork"
                )
            if len(branches) > settings.max_fork_width:
                raise ValidationError(
                    f"Fork '{key}' exceeds max width {settings.max_fork_width}.",
                    error_code="fork_too_wide",
                )

        lease = body.get("lease")
        if step_type == "exclusive" and not lease:
            raise ValidationError(
                f"Exclusive step '{key}' requires 'lease'.", error_code="bad_exclusive"
            )

        plan_ref = body.get("plan")
        if step_type == "call" and not plan_ref:
            raise ValidationError(
                f"Call step '{key}' requires 'plan'.", error_code="bad_call"
            )

        steps[key] = ParsedStep(
            key=key,
            type=step_type,
            next=[str(x) for x in nxt],
            lease=str(lease) if lease else None,
            plan=str(plan_ref) if plan_ref else None,
            max_attempts=max(1, int(body.get("max_attempts") or body.get("retries", 0) + 1)),
            branches=[str(b) for b in branches],
        )

    if entry not in steps:
        raise ValidationError(
            f"Entry '{entry}' is not a defined step.", error_code="bad_entry"
        )

    # Referential checks
    for s in steps.values():
        for n in s.next + s.branches:
            if n not in steps:
                raise ValidationError(
                    f"Step '{s.key}' references unknown step '{n}'.",
                    error_code="dangling_ref",
                )

    return ParsedPlan(
        name=name,
        version=version,
        description=str(description) if description else None,
        entry=entry,
        steps=steps,
        raw_yaml=raw,
    )
