from __future__ import annotations

from app.activities.definitions import ALL_DEFINITIONS, definitions_by_type
from app.activities.fields import ActivityDefinition
from app.core.exceptions import ValidationError

ACTIVITY_REGISTRY: dict[str, ActivityDefinition] = definitions_by_type()


def list_activity_types() -> list[str]:
    return sorted(ACTIVITY_REGISTRY.keys())


def get_definition(activity_type: str) -> ActivityDefinition:
    try:
        return ACTIVITY_REGISTRY[activity_type]
    except KeyError as exc:
        raise ValidationError(
            f"Unknown activity type '{activity_type}'. "
            f"Known types: {', '.join(list_activity_types())}.",
            error_code="bad_activity_type",
        ) from exc


def catalog() -> list[dict]:
    return [ACTIVITY_REGISTRY[t].to_dict() for t in list_activity_types()]
