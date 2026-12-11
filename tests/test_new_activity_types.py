from __future__ import annotations

from tests.conftest import drive_queued_workers

SET_SWITCH_YAML = """
name: set-switch
version: 1
entry: init
activities:
  init:
    type: set
    vars:
      phase: go
    next: [route]
  route:
    type: switch
    match: input.mode
    cases:
      a: path_a
      b: path_b
    default: path_a
  path_a:
    type: script
    command: ["echo", "a"]
  path_b:
    type: script
    command: ["echo", "b"]
"""

SEQUENCE_YAML = """
name: seq-demo
version: 1
entry: pipe
activities:
  pipe:
    type: sequence
    children: [one, two]
    next: [done]
  one:
    type: sleep
    seconds: 0
  two:
    type: test
    assert: "true"
  done:
    type: script
    command: ["echo", "done"]
"""

HTTP_YAML = """
name: http-demo
version: 1
entry: ping
activities:
  ping:
    type: http
    method: GET
    url: "https://example.test/health"
    expect_status: 200
    next: [ok]
  ok:
    type: script
    command: ["echo", "ok"]
"""


async def test_set_and_switch(client):
    wf = (await client.post("/api/v1/workflows", json={"yaml": SET_SWITCH_YAML})).json()
    run = (
        await client.post(
            "/api/v1/runs",
            json={"workflow_id": wf["id"], "input": {"mode": "b"}},
        )
    ).json()
    assert run["context_payload"]["phase"] == "go"
    by_key = {a["activity_key"]: a for a in run["activities"]}
    # init set completed, switch running/queued child path_b
    run = (await client.get(f"/api/v1/runs/{run['id']}")).json()
    by_key = {a["activity_key"]: a for a in run["activities"]}
    assert by_key["init"]["status"] == "succeeded"
    assert by_key["path_b"]["status"] in {"queued", "pending", "succeeded", "running"}

    await drive_queued_workers(client, run["id"])
    await drive_queued_workers(client, run["id"])
    final = (await client.get(f"/api/v1/runs/{run['id']}")).json()
    assert final["status"] == "succeeded"
    by_key = {a["activity_key"]: a for a in final["activities"]}
    assert by_key["path_b"]["status"] == "succeeded"
    assert by_key["path_a"]["status"] == "skipped"


async def test_sequence(client):
    wf = (await client.post("/api/v1/workflows", json={"yaml": SEQUENCE_YAML})).json()
    run = (await client.post("/api/v1/runs", json={"workflow_id": wf["id"]})).json()
    await drive_queued_workers(client, run["id"])
    await drive_queued_workers(client, run["id"])
    await drive_queued_workers(client, run["id"])
    final = (await client.get(f"/api/v1/runs/{run['id']}")).json()
    assert final["status"] == "succeeded"


async def test_http_claim_execution_payload(client):
    wf = (await client.post("/api/v1/workflows", json={"yaml": HTTP_YAML})).json()
    run = (await client.post("/api/v1/runs", json={"workflow_id": wf["id"]})).json()
    ping = next(a for a in run["activities"] if a["activity_key"] == "ping")
    assert ping["status"] == "queued"
    claim = await client.post(
        f"/api/v1/activities/{ping['id']}/claim", json={"worker_id": "http-worker"}
    )
    assert claim.status_code == 200
    body = claim.json()
    assert body["execution"]["kind"] == "http"
    assert body["execution"]["url"] == "https://example.test/health"
    assert body["execution"]["expect_status"] == 200

    rep = await client.post(
        f"/api/v1/activities/{ping['id']}/report",
        json={
            "worker_id": "http-worker",
            "attempt_token": body["attempt_token"],
            "seq": 1,
            "outcome": "succeeded",
            "output": {"status_code": 200},
        },
    )
    assert rep.status_code == 200
    await drive_queued_workers(client, run["id"])
    final = (await client.get(f"/api/v1/runs/{run['id']}")).json()
    assert final["status"] == "succeeded"


async def test_list_activities_filter(client):
    wf = (await client.post("/api/v1/workflows", json={"yaml": HTTP_YAML})).json()
    run = (await client.post("/api/v1/runs", json={"workflow_id": wf["id"]})).json()
    queued = await client.get(f"/api/v1/runs/{run['id']}/activities", params={"status": "queued"})
    assert queued.status_code == 200
    assert all(a["status"] == "queued" for a in queued.json())
