from __future__ import annotations

from tests.conftest import SEQUENTIAL_YAML


async def _register_and_start(client):
    plan = (
        await client.post("/api/v1/plans", json={"yaml": SEQUENTIAL_YAML})
    ).json()
    run = (
        await client.post("/api/v1/runs", json={"plan_id": plan["id"], "input": {"x": 1}})
    ).json()
    return plan, run


async def test_health(client):
    assert (await client.get("/health")).json()["status"] == "ok"


async def test_happy_path_sequential(client):
    _plan, run = await _register_and_start(client)
    by_key = {s["step_key"]: s for s in run["steps"]}
    assert by_key["prepare"]["status"] == "queued"
    assert by_key["finish"]["status"] == "pending"

    claim = await client.post(
        f"/api/v1/steps/{by_key['prepare']['id']}/claim",
        json={"worker_id": "w1"},
    )
    assert claim.status_code == 200
    fence = claim.json()["fence_token"]

    ok = await client.post(
        f"/api/v1/steps/{by_key['prepare']['id']}/report",
        json={
            "worker_id": "w1",
            "fence_token": fence,
            "seq": 1,
            "status": "succeeded",
            "output": {"ok": True},
        },
    )
    assert ok.status_code == 200

    run2 = (await client.get(f"/api/v1/runs/{run['id']}")).json()
    by_key = {s["step_key"]: s for s in run2["steps"]}
    assert by_key["prepare"]["status"] == "succeeded"
    assert by_key["finish"]["status"] == "queued"

    claim2 = await client.post(
        f"/api/v1/steps/{by_key['finish']['id']}/claim",
        json={"worker_id": "w2"},
    )
    fence2 = claim2.json()["fence_token"]
    done = await client.post(
        f"/api/v1/steps/{by_key['finish']['id']}/report",
        json={
            "worker_id": "w2",
            "fence_token": fence2,
            "seq": 1,
            "status": "succeeded",
        },
    )
    assert done.status_code == 200
    final = (await client.get(f"/api/v1/runs/{run['id']}")).json()
    assert final["status"] == "succeeded"


async def test_reject_duplicate_and_bad_fence(client):
    _plan, run = await _register_and_start(client)
    prep = next(s for s in run["steps"] if s["step_key"] == "prepare")
    claim = await client.post(
        f"/api/v1/steps/{prep['id']}/claim", json={"worker_id": "w1"}
    )
    fence = claim.json()["fence_token"]

    body = {
        "worker_id": "w1",
        "fence_token": fence,
        "seq": 1,
        "status": "succeeded",
    }
    assert (await client.post(f"/api/v1/steps/{prep['id']}/report", json=body)).status_code == 200

    # duplicate seq
    dup = await client.post(f"/api/v1/steps/{prep['id']}/report", json=body)
    assert dup.status_code == 409
    assert dup.json()["error"] in {"bad_seq", "step_terminal"}

    # fresh run for fence test
    run_b = (
        await client.post("/api/v1/runs", json={"plan_id": _plan["id"]})
    ).json()
    prep_b = next(s for s in run_b["steps"] if s["step_key"] == "prepare")
    claim_b = await client.post(
        f"/api/v1/steps/{prep_b['id']}/claim", json={"worker_id": "w1"}
    )
    bad = await client.post(
        f"/api/v1/steps/{prep_b['id']}/report",
        json={
            "worker_id": "w1",
            "fence_token": "deadbeef",
            "seq": 1,
            "status": "succeeded",
        },
    )
    assert bad.status_code == 409
    assert bad.json()["error"] == "bad_fence"
    _ = claim_b


async def test_exclusive_lease_conflict(client):
    yaml_two = """
name: lease-demo
version: 1
entry: a
steps:
  a:
    type: exclusive
    lease: shared-lock
    next: []
"""
    # Same lease name on two concurrent runs
    plan = (await client.post("/api/v1/plans", json={"yaml": yaml_two})).json()
    run1 = (await client.post("/api/v1/runs", json={"plan_id": plan["id"]})).json()
    run2 = (await client.post("/api/v1/runs", json={"plan_id": plan["id"]})).json()
    s1 = run1["steps"][0]
    s2 = run2["steps"][0]

    c1 = await client.post(f"/api/v1/steps/{s1['id']}/claim", json={"worker_id": "w1"})
    assert c1.status_code == 200
    c2 = await client.post(f"/api/v1/steps/{s2['id']}/claim", json={"worker_id": "w2"})
    assert c2.status_code == 409
    assert c2.json()["error"] == "lease_held"
