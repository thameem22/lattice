from __future__ import annotations

LEGAL_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"queued", "skipped"},
    "queued": {"running", "pending"},
    "running": {"succeeded", "failed", "queued"},
    "succeeded": set(),
    "failed": set(),
    "skipped": set(),
}

TERMINAL = frozenset({"succeeded", "failed", "skipped"})
WORKER_TYPES = frozenset({"script", "sleep", "test", "http"})
CONTROL_TYPES = frozenset({"parallel", "mutex", "retry", "sequence", "switch", "set"})


def can_transition(from_status: str, to_status: str) -> bool:
    return to_status in LEGAL_TRANSITIONS.get(from_status, set())
