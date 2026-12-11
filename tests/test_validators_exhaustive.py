from __future__ import annotations

import pytest

from app.activities.validators import collect_refs, validate_activity_body
from app.core.exceptions import ValidationError


@pytest.mark.parametrize(
    "body",
    [
        {"type": "script", "command": ["echo", "x"]},
        {"type": "sleep", "seconds": 2},
        {"type": "test", "assert": "true"},
        {"type": "retry", "then": "child", "max_attempts": 2},
        {"type": "parallel", "branches": ["a", "b"]},
        {"type": "mutex", "lock": "L", "then": "child"},
        {"type": "sequence", "children": ["a", "b"]},
        {"type": "http", "url": "http://x"},
        {
            "type": "switch",
            "match": "input.mode",
            "cases": {"a": "path_a"},
            "default": "path_a",
        },
        {"type": "set", "vars": {"k": 1}},
    ],
)
def test_all_types_validate(body):
    d = validate_activity_body("node", body)
    assert d.type == body["type"]


@pytest.mark.parametrize(
    "body,code",
    [
        ({"type": "script"}, "missing_field"),
        ({"type": "sleep"}, "missing_field"),
        ({"type": "test"}, "missing_field"),
        ({"type": "mutex", "lock": "L"}, "missing_field"),
        ({"type": "parallel", "branches": []}, "bad_parallel"),
        ({"type": "sequence", "children": []}, "bad_sequence"),
        ({"type": "http"}, "missing_field"),
        ({"type": "set", "vars": {}}, "bad_set"),
        (
            {
                "type": "parallel",
                "branches": [f"b{i}" for i in range(11)],
                "max_parallel": 10,
            },
            "parallel_too_wide",
        ),
        (
            {"type": "http", "url": "http://x", "body": "a", "json": {"b": 1}},
            "bad_http_body",
        ),
    ],
)
def test_validation_errors(body, code):
    with pytest.raises(ValidationError) as ei:
        validate_activity_body("node", body)
    assert ei.value.error_code == code


def test_collect_refs_switch_and_parallel():
    from app.activities.registry import get_definition

    body = {
        "type": "switch",
        "match": "input.x",
        "cases": {"1": "a", "2": "b"},
        "default": "c",
        "next": ["d"],
    }
    refs = collect_refs(body, get_definition("switch"))
    assert set(refs) >= {"a", "b", "c", "d"}

    body2 = {"type": "parallel", "branches": ["x", "y"], "next": "z"}
    refs2 = collect_refs(body2, get_definition("parallel"))
    assert set(refs2) >= {"x", "y", "z"}


def test_unknown_type():
    with pytest.raises(ValidationError) as ei:
        validate_activity_body("n", {"type": "nope"})
    assert ei.value.error_code == "bad_activity_type"
