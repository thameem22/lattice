from __future__ import annotations

import pytest

from app.core.exceptions import ValidationError
from app.workflows.parser import parse_workflow_yaml
from tests.conftest import PARALLEL_YAML, SIMPLE_YAML


def test_parse_simple():
    wf = parse_workflow_yaml(SIMPLE_YAML)
    assert wf.name == "simple-pipeline"
    assert wf.activities["build"].type == "script"
    assert wf.activities["wait"].seconds == 1


def test_parse_parallel_and_retry_nested():
    wf = parse_workflow_yaml(PARALLEL_YAML)
    assert wf.activities["fanout"].branches == ["a", "b"]

    raw = """
name: retry-nest
version: 1
entry: r
activities:
  r:
    type: retry
    max_attempts: 3
    activity:
      type: script
      command: ["echo", "x"]
"""
    wf2 = parse_workflow_yaml(raw)
    assert "r__body" in wf2.activities
    assert wf2.activities["r"].then == "r__body"


def test_parallel_too_wide():
    branches = ", ".join(f"b{i}" for i in range(11))
    bodies = "\n".join(f"  b{i}:\n    type: sleep\n    seconds: 1" for i in range(11))
    raw = f"""
name: wide
version: 1
entry: p
activities:
  p:
    type: parallel
    branches: [{branches}]
{bodies}
"""
    with pytest.raises(ValidationError) as ei:
        parse_workflow_yaml(raw)
    assert ei.value.error_code == "parallel_too_wide"
