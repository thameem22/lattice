from __future__ import annotations

LEGAL_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"queued"},
    "queued": {"running", "pending"},
    "running": {"succeeded", "failed", "queued"},
    "succeeded": set(),
    "failed": set(),
}

TERMINAL = frozenset({"succeeded", "failed"})
WORKER_TYPES = frozenset({"script", "sleep", "test"})


def can_transition(from_status: str, to_status: str) -> bool:
    return to_status in LEGAL_TRANSITIONS.get(from_status, set())
