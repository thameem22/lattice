from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


FieldKind = Literal[
    "string",
    "int",
    "bool",
    "string_list",
    "object",
    "activity_ref",
    "activity_ref_list",
    "command",
    "cases",
    "vars",
]


@dataclass(frozen=True)
class FieldSpec:
    """One YAML field on an activity body."""

    name: str
    kind: FieldKind
    required: bool = False
    description: str = ""
    default: Any = None
    min_value: int | None = None
    max_value: int | None = None
    examples: tuple[Any, ...] = ()

    def describe(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "required": self.required,
            "description": self.description,
            "default": self.default,
            "min_value": self.min_value,
            "max_value": self.max_value,
            "examples": list(self.examples),
        }


# Shared / common fields appearing on many activities
COMMON_NEXT = FieldSpec(
    name="next",
    kind="activity_ref_list",
    required=False,
    description="Activities to queue after this one succeeds.",
    default=[],
    examples=(["finalize"], ["a", "b"]),
)

COMMON_TYPE = FieldSpec(
    name="type",
    kind="string",
    required=True,
    description="Activity type discriminator.",
)

COMMON_MAX_ATTEMPTS = FieldSpec(
    name="max_attempts",
    kind="int",
    required=False,
    description="How many times a failing worker activity may be retried.",
    default=1,
    min_value=1,
    max_value=100,
    examples=(1, 3, 5),
)


@dataclass
class ActivityDefinition:
    """Machine-readable definition of one activity type for YAML authors and the parser."""

    type: str
    category: Literal["worker", "control"]
    summary: str
    description: str
    fields: list[FieldSpec] = field(default_factory=list)
    yaml_example: str = ""
    notes: tuple[str, ...] = ()
    claimed_by_worker: bool = False

    def field_map(self) -> dict[str, FieldSpec]:
        return {f.name: f for f in self.fields}

    def required_fields(self) -> list[str]:
        return [f.name for f in self.fields if f.required and f.name != "type"]

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "category": self.category,
            "summary": self.summary,
            "description": self.description,
            "claimed_by_worker": self.claimed_by_worker,
            "fields": [f.describe() for f in self.fields],
            "yaml_example": self.yaml_example,
            "notes": list(self.notes),
            "required_fields": self.required_fields(),
        }
