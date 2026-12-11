"""Typed activity catalog used to validate and document workflow YAML."""

from app.activities.registry import ACTIVITY_REGISTRY, get_definition, list_activity_types

__all__ = ["ACTIVITY_REGISTRY", "get_definition", "list_activity_types"]
