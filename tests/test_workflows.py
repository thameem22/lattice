from __future__ import annotations

from tests.conftest import (
    MUTEX_YAML,
    PARALLEL_YAML,
    SIMPLE_YAML,
    drive_queued_workers,
)


async def test_health(client):
    assert (await client.get("/health")).json()["status"] == "ok"


async def test_simple_pipeline(client):
    wf = (await client.post("/api/v1/workflows", json={"yaml": SIMPLE_YAML})).json()
    run = (
        await client.post(
            "/api/v1/runs",
            json={"workflow_id": wf["id"], "idempotency_key": "simple-1"},
        )
    ).json()
    assert run["status"] == "running"
    build = next(a for a in run["activities"] if a["activity_key"] == "build")
    assert build["status"] == "queued"

    await drive_queued_workers(client, run["id"])
    await drive_queued_workers(client, run["id"])
    await drive_queued_workers(client, run["id"])

    final = (await client.get(f"/api/v1/runs/{run['id']}")).json()
    assert final["status"] == "succeeded"
    status = (await client.get(f"/api/v1/runs/{run['id']}/status")).json()
    assert status["counts"].get("succeeded") == 3

    again = (
        await client.post(
            "/api/v1/runs",
            json={"workflow_id": wf["id"], "idempotency_key": "simple-1"},
        )
    ).json()
    assert again["id"] == run["id"]


async def test_reject_bad_token_and_duplicate_seq(client):
    wf = (await client.post("/api/v1/workflows", json={"yaml": SIMPLE_YAML})).json()
    run = (await client.post("/api/v1/runs", json={"workflow_id": wf["id"]})).json()
    build = next(a for a in run["activities"] if a["activity_key"] == "build")
    claim = await client.post(
        f"/api/v1/activities/{build['id']}/claim", json={"worker_id": "w1"}
    )
    token = claim.json()["attempt_token"]

    bad = await client.post(
        f"/api/v1/activities/{build['id']}/report",
        json={
            "worker_id": "w1",
            "attempt_token": "nope",
            "seq": 1,
            "outcome": "succeeded",
        },
    )
    assert bad.status_code == 409
    assert bad.json()["error"] == "bad_token"

    ok = await client.post(
        f"/api/v1/activities/{build['id']}/report",
        json={
            "worker_id": "w1",
            "attempt_token": token,
            "seq": 1,
            "outcome": "succeeded",
        },
    )
    assert ok.status_code == 200
    dup = await client.post(
        f"/api/v1/activities/{build['id']}/report",
        json={
            "worker_id": "w1",
            "attempt_token": token,
            "seq": 1,
            "outcome": "succeeded",
        },
    )
    assert dup.status_code == 409


async def test_parallel_join(client):
    wf = (await client.post("/api/v1/workflows", json={"yaml": PARALLEL_YAML})).json()
    run = (await client.post("/api/v1/runs", json={"workflow_id": wf["id"]})).json()
    run = (await client.get(f"/api/v1/runs/{run['id']}")).json()
    by_key = {a["activity_key"]: a for a in run["activities"]}
    assert by_key["fanout"]["status"] == "running"
    assert by_key["a"]["status"] == "queued"
    assert by_key["b"]["status"] == "queued"

    await drive_queued_workers(client, run["id"])
    await drive_queued_workers(client, run["id"])

    final = (await client.get(f"/api/v1/runs/{run['id']}")).json()
    assert final["status"] == "succeeded"
    by_key = {a["activity_key"]: a for a in final["activities"]}
    assert by_key["join_done"]["status"] == "succeeded"


async def test_mutex_blocks_second_run(client):
    wf = (await client.post("/api/v1/workflows", json={"yaml": MUTEX_YAML})).json()
    run1 = await client.post("/api/v1/runs", json={"workflow_id": wf["id"]})
    assert run1.status_code == 201
    run2 = await client.post("/api/v1/runs", json={"workflow_id": wf["id"]})
    assert run2.status_code == 409
    assert run2.json()["error"] == "mutex_held"

    # finish first run so mutex releases
    rid = run1.json()["id"]
    await drive_queued_workers(client, rid)
    final = (await client.get(f"/api/v1/runs/{rid}")).json()
    assert final["status"] == "succeeded"

    run3 = await client.post("/api/v1/runs", json={"workflow_id": wf["id"]})
    assert run3.status_code == 201
