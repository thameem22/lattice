from __future__ import annotations

"""Helpers that turn the activity catalog into author-facing documentation blobs."""

from app.activities.definitions import ALL_DEFINITIONS, catalog_markdown
from app.activities.registry import list_activity_types


def yaml_cheatsheet() -> str:
    lines = [
        "# Workflow YAML cheatsheet",
        "",
        "```yaml",
        "name: my-workflow",
        "version: 1",
        "description: optional",
        "entry: first_activity_key",
        "activities:",
        "  first_activity_key:",
        "    type: <one of: " + ", ".join(list_activity_types()) + ">",
        "    # ... type-specific fields ...",
        "    next: [optional_next_key]",
        "```",
        "",
        "Worker types (claim + report): script, sleep, test, http",
        "Control types (engine-managed): retry, parallel, mutex, sequence, switch, set",
        "",
    ]
    for d in ALL_DEFINITIONS:
        lines.append(f"## {d.type}")
        lines.append("")
        lines.append(d.yaml_example)
        lines.append("")
    return "\n".join(lines)


def required_fields_table() -> list[dict[str, str]]:
    rows = []
    for d in ALL_DEFINITIONS:
        rows.append(
            {
                "type": d.type,
                "category": d.category,
                "required": ", ".join(d.required_fields()) or "(none beyond type)",
                "summary": d.summary,
            }
        )
    return rows


def full_documentation_bundle() -> dict[str, object]:
    return {
        "types": list_activity_types(),
        "cheatsheet": yaml_cheatsheet(),
        "catalog_markdown": catalog_markdown(),
        "required_fields": required_fields_table(),
        "counts": {
            "total": len(ALL_DEFINITIONS),
            "worker": sum(1 for d in ALL_DEFINITIONS if d.category == "worker"),
            "control": sum(1 for d in ALL_DEFINITIONS if d.category == "control"),
        },
    }
