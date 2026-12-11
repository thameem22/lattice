from __future__ import annotations

# Step lifecycle. Workers drive queued→running→terminal via reports.
# Engine drives pending→queued when scheduling.

LEGAL_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"queued"},
    "queued": {"running", "pending"},  # pending = re-queue after dead worker reclaim
    "running": {"succeeded", "failed", "queued"},  # queued = retry
    "succeeded": set(),
    "failed": set(),
}

TERMINAL = frozenset({"succeeded", "failed"})


def can_transition(from_status: str, to_status: str) -> bool:
    return to_status in LEGAL_TRANSITIONS.get(from_status, set())
