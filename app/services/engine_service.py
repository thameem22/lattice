from __future__ import annotations

import secrets
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.engine.accept import ReportInput, accept_report
from app.engine.leases import acquire_lease, is_lease_expired, release_lease
from app.engine.state_machine import can_transition
from app.models.plan import PlanDefinition
from app.models.run import Run, StepRun
from app.persistence.event_repo import EventRepository
from app.persistence.plan_repo import PlanRepository
from app.persistence.run_repo import RunRepository
from app.plans.parser import parse_plan_yaml


async def register_plan(db: AsyncSession, *, raw_yaml: str, created_by: str) -> PlanDefinition:
    parsed = parse_plan_yaml(raw_yaml)
    existing = await PlanRepository(db).get_by_name_version(parsed.name, parsed.version)
    if existing is not None:
        raise ConflictError(
            f"Plan {parsed.name}@v{parsed.version} already exists.",
            error_code="plan_exists",
        )
    return await PlanRepository(db).create(parsed, created_by=created_by)


async def start_run(
    db: AsyncSession,
    *,
    plan_id: str,
    created_by: str,
    input_payload: dict[str, Any] | None = None,
) -> Run:
    plan = await PlanRepository(db).get(plan_id)
    if plan is None:
        raise NotFoundError("Plan not found.", error_code="plan_not_found")

    graph = plan.graph
    steps_spec = []
    for key, body in graph["steps"].items():
        steps_spec.append(
            {
                "step_key": key,
                "step_type": body["type"],
                "lease_name": body.get("lease"),
                "max_attempts": body.get("max_attempts", 1),
            }
        )

    run = await RunRepository(db).create_run(
        plan_id=plan_id,
        created_by=created_by,
        input_payload=input_payload,
        steps=steps_spec,
    )
    events = EventRepository(db)
    await events.append_replay(
        run_id=run.id, event_type="run_created", payload={"plan_id": plan_id}
    )

    # Queue entry step
    entry_key = graph["entry"]
    entry = next(s for s in run.steps if s.step_key == entry_key)
    await _set_status(db, entry, "queued", seq=0)
    await events.append_replay(
        run_id=run.id,
        event_type="step_queued",
        payload={"step_id": entry.id, "step_key": entry_key},
    )
    run.status = "running"
    await db.flush()
    return await RunRepository(db).get(run.id)  # type: ignore[return-value]


async def _set_status(
    db: AsyncSession, step: StepRun, to_status: str, *, seq: int
) -> None:
    if not can_transition(step.status, to_status):
        raise ValidationError(
            f"Cannot move step {step.step_key} {step.status}→{to_status}",
            error_code="illegal_transition",
        )
    from_status = step.status
    step.status = to_status
    await EventRepository(db).append_transition(
        run_id=step.run_id,
        step_id=step.id,
        step_key=step.step_key,
        from_status=from_status,
        to_status=to_status,
        seq=seq,
    )
    await db.flush()


async def claim_step(
    db: AsyncSession,
    *,
    step_id: str,
    worker_id: str,
) -> StepRun:
    """Worker claims a queued step → running, issuing a fence token."""
    repo = RunRepository(db)
    step = await repo.get_step(step_id)
    if step is None:
        raise NotFoundError("Step not found.", error_code="step_not_found")
    if step.status != "queued":
        raise ConflictError(
            f"Step is {step.status}, not queued.",
            error_code="not_queued",
        )

    if step.lease_name or step.step_type == "exclusive":
        lease_name = step.lease_name
        if not lease_name:
            raise ValidationError("Exclusive step missing lease name.", error_code="no_lease")
        lease = await acquire_lease(
            db,
            name=lease_name,
            run_id=step.run_id,
            step_id=step.id,
            worker_id=worker_id,
        )
        step.fence_token = lease.fence_token
    else:
        step.fence_token = secrets.token_hex(16)

    from_status = step.status
    step.status = "running"
    step.worker_id = worker_id
    step.expected_seq = 1
    await EventRepository(db).append_transition(
        run_id=step.run_id,
        step_id=step.id,
        step_key=step.step_key,
        from_status=from_status,
        to_status="running",
        seq=0,
    )
    await EventRepository(db).append_replay(
        run_id=step.run_id,
        event_type="step_claimed",
        payload={"step_id": step.id, "worker_id": worker_id, "fence": step.fence_token},
    )
    await db.flush()
    await db.refresh(step)
    return step


async def report_step(
    db: AsyncSession,
    *,
    step_id: str,
    worker_id: str,
    fence_token: str,
    seq: int,
    to_status: str,
    output: dict | None = None,
    error_message: str | None = None,
) -> StepRun:
    repo = RunRepository(db)
    step = await repo.get_step(step_id)
    if step is None:
        raise NotFoundError("Step not found.", error_code="step_not_found")

    expired = await is_lease_expired(db, step.lease_name)
    from_status = step.status
    accept_report(
        step,
        ReportInput(
            step_id=step_id,
            worker_id=worker_id,
            fence_token=fence_token,
            seq=seq,
            to_status=to_status,
            output=output,
            error_message=error_message,
        ),
        lease_expired=expired,
    )

    await EventRepository(db).append_transition(
        run_id=step.run_id,
        step_id=step.id,
        step_key=step.step_key,
        from_status=from_status,
        to_status=to_status,
        seq=seq,
    )
    await EventRepository(db).append_replay(
        run_id=step.run_id,
        event_type="step_reported",
        payload={
            "step_id": step.id,
            "to_status": to_status,
            "seq": seq,
            "worker_id": worker_id,
        },
    )

    if to_status in {"succeeded", "failed"} and step.lease_name:
        await release_lease(db, name=step.lease_name, fence_token=fence_token)

    if to_status == "succeeded":
        await _advance_run(db, step)
    elif to_status == "failed":
        if step.attempt < step.max_attempts:
            step.status = "queued"
            step.fence_token = None
            step.worker_id = None
            step.expected_seq = 1
            await EventRepository(db).append_replay(
                run_id=step.run_id,
                event_type="step_retry_queued",
                payload={"step_id": step.id, "attempt": step.attempt},
            )
        else:
            run = await repo.get(step.run_id)
            if run:
                run.status = "failed"

    await db.flush()
    await db.refresh(step)
    return step


async def _advance_run(db: AsyncSession, completed: StepRun) -> None:
    run = await RunRepository(db).get(completed.run_id)
    if run is None:
        return
    plan = await PlanRepository(db).get(run.plan_id)
    if plan is None:
        return
    graph = plan.graph
    body = graph["steps"][completed.step_key]
    nxt = body.get("next") or []
    if body.get("type") == "fork":
        nxt = body.get("branches") or []

    by_key = {s.step_key: s for s in run.steps}
    for key in nxt:
        child_spec = graph["steps"][key]
        if child_spec.get("type") == "join":
            continue  # joins are released only when all predecessors succeed
        child = by_key[key]
        if child.status == "pending":
            await _set_status(db, child, "queued", seq=0)
            await EventRepository(db).append_replay(
                run_id=run.id,
                event_type="step_queued",
                payload={"step_id": child.id, "step_key": key},
            )

    # Join: if this step's successors include a join, only queue join when all preds done
    for key, spec in graph["steps"].items():
        if spec.get("type") != "join":
            continue
        # predecessors = steps that list this join in next
        preds = [
            k
            for k, s in graph["steps"].items()
            if key in (s.get("next") or []) or key in (s.get("branches") or [])
        ]
        if not preds:
            continue
        if all(by_key[p].status == "succeeded" for p in preds):
            join_step = by_key[key]
            if join_step.status == "pending":
                await _set_status(db, join_step, "queued", seq=0)
                await EventRepository(db).append_replay(
                    run_id=run.id,
                    event_type="step_queued",
                    payload={"step_id": join_step.id, "step_key": key},
                )

    # Run complete when all steps terminal-success and no pending/queued/running
    if all(s.status == "succeeded" for s in run.steps):
        run.status = "succeeded"
    await db.flush()
