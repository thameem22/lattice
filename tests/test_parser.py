from __future__ import annotations

import pytest

from app.core.exceptions import ValidationError
from app.plans.parser import parse_plan_yaml
from tests.conftest import SEQUENTIAL_YAML


def test_parse_sequential():
    plan = parse_plan_yaml(SEQUENTIAL_YAML)
    assert plan.name == "sequential-demo"
    assert plan.entry == "prepare"
    assert plan.steps["finish"].type == "exclusive"
    assert plan.steps["finish"].lease == "demo-lock"


def test_fork_too_wide():
    raw = """
name: wide
version: 1
entry: f
steps:
  f:
    type: fork
    branches: [a1, a2, a3, a4, a5, a6, a7, a8, a9, a10, a11]
  a1: {type: run}
  a2: {type: run}
  a3: {type: run}
  a4: {type: run}
  a5: {type: run}
  a6: {type: run}
  a7: {type: run}
  a8: {type: run}
  a9: {type: run}
  a10: {type: run}
  a11: {type: run}
"""
    with pytest.raises(ValidationError) as ei:
        parse_plan_yaml(raw)
    assert ei.value.error_code == "fork_too_wide"
