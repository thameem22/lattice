from __future__ import annotations

from enum import Enum


class ActivityType(str, Enum):
    SCRIPT = "script"
    SLEEP = "sleep"
    TEST = "test"
    RETRY = "retry"
    PARALLEL = "parallel"
    MUTEX = "mutex"
    SEQUENCE = "sequence"
    HTTP = "http"
    SWITCH = "switch"
    SET = "set"


WORKER_EXECUTED = frozenset(
    {
        ActivityType.SCRIPT.value,
        ActivityType.SLEEP.value,
        ActivityType.TEST.value,
        ActivityType.HTTP.value,
    }
)

ENGINE_CONTROL = frozenset(
    {
        ActivityType.RETRY.value,
        ActivityType.PARALLEL.value,
        ActivityType.MUTEX.value,
        ActivityType.SEQUENCE.value,
        ActivityType.SWITCH.value,
        ActivityType.SET.value,
    }
)

ALL_ACTIVITY_TYPES = frozenset(t.value for t in ActivityType)
