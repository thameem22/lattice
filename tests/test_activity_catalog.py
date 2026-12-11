from __future__ import annotations

from app.activities.definitions import ALL_DEFINITIONS, catalog_markdown, definitions_by_type
from app.activities.handlers import (
    is_control_activity,
    is_worker_activity,
    merge_vars,
    resolve_switch_target,
    worker_claim_payload,
)
from app.activities.registry import ACTIVITY_REGISTRY, catalog, list_activity_types
from app.activities.types import ActivityType
from app.activities.validators import validate_activity_body
from app.core.exceptions import ValidationError
import pytest


def test_exactly_ten_activity_types():
    types = list_activity_types()
    assert len(types) == 10
    assert set(types) == {t.value for t in ActivityType}
    assert len(ALL_DEFINITIONS) == 10
    assert len(ACTIVITY_REGISTRY) == 10


def test_each_definition_has_example_and_fields():
    for d in ALL_DEFINITIONS:
        assert d.type
        assert d.summary
        assert d.description
        assert d.yaml_example
        assert d.fields
        assert "type" in d.field_map()
        payload = d.to_dict()
        assert payload["type"] == d.type
        assert isinstance(payload["fields"], list)
        assert payload["yaml_example"]


def test_catalog_endpoint_shape(client):
    # async test via httpx client fixture name collision — use registry directly here
    items = catalog()
    assert len(items) == 10
    names = {i["type"] for i in items}
    assert names == set(list_activity_types())


async def test_catalog_http(client):
    resp = await client.get("/api/v1/activity-types")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 10
    script = next(x for x in body if x["type"] == "script")
    assert script["claimed_by_worker"] is True
    assert "command" in script["required_fields"]


def test_catalog_markdown_mentions_all_types():
    md = catalog_markdown()
    assert md.startswith("# Lattice activity catalog")
    for t in list_activity_types():
        assert f"`{t}`" in md


def test_worker_and_control_partition():
    for t in ("script", "sleep", "test", "http"):
        assert is_worker_activity(t)
        assert not is_control_activity(t)
    for t in ("retry", "parallel", "mutex", "sequence", "switch", "set"):
        assert is_control_activity(t)
        assert not is_worker_activity(t)


def test_worker_claim_payloads():
    assert worker_claim_payload("script", {"command": ["echo", "x"]})["kind"] == "script"
    assert worker_claim_payload("sleep", {"seconds": 3})["seconds"] == 3
    assert worker_claim_payload("test", {"assert": "true"})["assert"] == "true"
    http = worker_claim_payload(
        "http", {"method": "post", "url": "http://x", "expect_status": 201}
    )
    assert http["method"] == "POST"
    assert http["expect_status"] == 201


def test_switch_resolution():
    cases = {"fast": "a", "slow": "b"}
    assert (
        resolve_switch_target(
            match="input.mode",
            cases=cases,
            default="c",
            input_payload={"mode": "fast"},
            context={},
        )
        == "a"
    )
    assert (
        resolve_switch_target(
            match="input.mode",
            cases=cases,
            default="c",
            input_payload={"mode": "other"},
            context={},
        )
        == "c"
    )
    assert (
        resolve_switch_target(
            match="vars.phase",
            cases={"start": "s"},
            default=None,
            input_payload={},
            context={"phase": "start"},
        )
        == "s"
    )


def test_merge_vars():
    assert merge_vars({"a": 1}, {"b": 2, "a": 3}) == {"a": 3, "b": 2}


def test_validate_script_ok():
    d = validate_activity_body("build", {"type": "script", "command": ["echo", "hi"]})
    assert d.type == "script"


def test_validate_script_missing_command():
    with pytest.raises(ValidationError) as ei:
        validate_activity_body("build", {"type": "script"})
    assert ei.value.error_code == "missing_field"


def test_validate_http_method():
    with pytest.raises(ValidationError) as ei:
        validate_activity_body(
            "ping",
            {"type": "http", "url": "http://x", "method": "TRACE"},
        )
    assert ei.value.error_code == "bad_http_method"


def test_validate_switch_cases():
    with pytest.raises(ValidationError):
        validate_activity_body(
            "route", {"type": "switch", "match": "input.x", "cases": {}}
        )


def test_definitions_by_type_complete():
    mapping = definitions_by_type()
    assert set(mapping) == set(list_activity_types())
