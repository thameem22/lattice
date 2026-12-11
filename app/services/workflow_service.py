from __future__ import annotations

import secrets
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.activities.handlers import (
    build_activity_config_snapshot,
    merge_vars,
    resolve_switch_target,
    worker_claim_payload,
)
from app.core.exceptions import ConflictError, NotFoundError, RejectedReportError, ValidationError
from app.engine.leases import acquire_mutex, release_mutex
from app.engine.state_machine import CONTROL_TYPES, TERMINAL, WORKER_TYPES, can_transition
from app.models.workflow import ActivityRun, WorkflowDefinition, WorkflowRun
from app.persistence.workflow_repo import WorkflowRepository
from app.workflows.parser import parse_workflow_yaml


def _activity_config(spec: dict[str, Any]) -> dict[str, Any]:
    return build_activity_config_snapshot(spec)


async def register_workflow(
    db: AsyncSession, *, raw_yaml: str, created_by: str
) -> WorkflowDefinition:
    parsed = parse_workflow_yaml(raw_yaml)
    repo = WorkflowRepository(db)
    existing = await repo.get_definition_by_name_version(parsed.name, parsed.version)
    if existing is not None:
        raise ConflictError(
            f"Workflow {parsed.name}@v{parsed.version} already exists.",
            error_code="workflow_exists",
        )
    return await repo.create_definition(parsed, created_by=created_by)


async def start_workflow(
    db: AsyncSession,
    *,
    workflow_id: str,
    created_by: str,
    input_payload: dict[str, Any] | None = None,
    idempotency_key: str | None = None,
) -> WorkflowRun:
    repo = WorkflowRepository(db)
    if idempotency_key:
        existing = await repo.get_run_by_idempotency(idempotency_key)
        if existing is not None:
            return existing

    wf = await repo.get_definition(workflow_id)
    if wf is None:
        raise NotFoundError("Workflow not found.", error_code="workflow_not_found")

    graph = wf.graph
    acts = []
    for key, spec in graph["activities"].items():
        acts.append(
            {
                "activity_key": key,
                "activity_type": spec["type"],
                "config": _activity_config(spec),
                "max_attempts": spec.get("max_attempts", 1),
                "mutex_name": spec.get("lock"),
            }
        )

    run = await repo.create_run(
        workflow_id=workflow_id,
        created_by=created_by,
        input_payload=input_payload,
        idempotency_key=idempotency_key,
        activities=acts,
    )
    run.status = "running"
    entry = next(a for a in run.activities if a.activity_key == graph["entry"])
    await _queue(db, entry)
    await db.flush()
    return await repo.get_run(run.id)  # type: ignore[return-value]


async def _set_status(db: AsyncSession, act: ActivityRun, to_status: str) -> None:
    if not can_transition(act.status, to_status):
        raise ValidationError(
            f"Cannot move {act.activity_key} {act.status}→{to_status}",
            error_code="illegal_transition",
        )
    from_status = act.status
    act.status = to_status
    await WorkflowRepository(db).append_event(
        workflow_run_id=act.workflow_run_id,
        activity_id=act.id,
        activity_key=act.activity_key,
        from_status=from_status,
        to_status=to_status,
    )
    await db.flush()


async def _queue(db: AsyncSession, act: ActivityRun) -> None:
    if act.status == "pending":
        await _set_status(db, act, "queued")
    # Control-flow nodes are advanced by the engine without a worker claim
    if act.activity_type in CONTROL_TYPES and act.status == "queued":
        await _activate_control(db, act)


async def _activate_control(db: AsyncSession, act: ActivityRun) -> None:
    """Auto-start control activities: queue children / take mutex."""
    repo = WorkflowRepository(db)
    run = await repo.get_run(act.workflow_run_id)
    if run is None:
        return
    wf = await repo.get_definition(run.workflow_id)
    if wf is None:
        return
    spec = wf.graph["activities"][act.activity_key]
    by_key = {a.activity_key: a for a in run.activities}

    await _set_status(db, act, "running")
    act.attempt_token = secrets.token_hex(16)
    act.worker_id = "engine"

    if act.activity_type == "parallel":
        for b in spec.get("branches") or []:
            await _queue(db, by_key[b])
    elif act.activity_type == "sequence":
        children = spec.get("children") or []
        if children:
            await _queue(db, by_key[children[0]])
    elif act.activity_type == "retry":
        then = spec.get("then")
        if then:
            child = by_key[then]
            child.max_attempts = spec.get("max_attempts", child.max_attempts)
            await _queue(db, child)
    elif act.activity_type == "mutex":
        lock = spec.get("lock")
        then = spec.get("then")
        lease = await acquire_mutex(
            db,
            name=lock,
            run_id=run.id,
            activity_id=act.id,
            worker_id="engine",
        )
        act.attempt_token = lease.fence_token
        act.mutex_name = lock
        if then:
            await _queue(db, by_key[then])
    elif act.activity_type == "set":
        run.context_payload = merge_vars(run.context_payload, spec.get("vars") or {})
        await _complete_control(db, act, wf.graph, by_key)
        return
    elif act.activity_type == "switch":
        target = resolve_switch_target(
            match=str(spec.get("match") or ""),
            cases=spec.get("cases") or {},
            default=spec.get("default"),
            input_payload=run.input_payload,
            context=run.context_payload,
        )
        if not target:
            act.status = "failed"
            act.error_message = "switch matched no case and has no default"
            await repo.append_event(
                workflow_run_id=run.id,
                activity_id=act.id,
                activity_key=act.activity_key,
                from_status="running",
                to_status="failed",
            )
            run.status = "failed"
            await db.flush()
            return
        # Mark non-selected case targets as skipped so the run can complete.
        case_targets = {str(v) for v in (spec.get("cases") or {}).values()}
        if spec.get("default"):
            case_targets.add(str(spec["default"]))
        for other in case_targets:
            if other != target and by_key[other].status == "pending":
                await _set_status(db, by_key[other], "skipped")
        await _queue(db, by_key[target])
    await db.flush()


async def claim_activity(
    db: AsyncSession, *, activity_id: str, worker_id: str
) -> ActivityRun:
    repo = WorkflowRepository(db)
    act = await repo.get_activity(activity_id)
    if act is None:
        raise NotFoundError("Activity not found.", error_code="activity_not_found")
    if act.activity_type not in WORKER_TYPES:
        raise ConflictError(
            f"Activity type '{act.activity_type}' is engine-managed; do not claim.",
            error_code="not_claimable",
        )
    if act.status != "queued":
        raise ConflictError(
            f"Activity is {act.status}, not queued.", error_code="not_queued"
        )

    from_status = act.status
    act.status = "running"
    act.worker_id = worker_id
    act.attempt_token = secrets.token_hex(16)
    act.expected_seq = 1
    await repo.append_event(
        workflow_run_id=act.workflow_run_id,
        activity_id=act.id,
        activity_key=act.activity_key,
        from_status=from_status,
        to_status="running",
        payload={"worker_id": worker_id},
    )
    await db.flush()
    await db.refresh(act)
    return act


async def report_activity(
    db: AsyncSession,
    *,
    activity_id: str,
    worker_id: str,
    attempt_token: str,
    seq: int,
    outcome: str,
    output: dict[str, Any] | None = None,
    error_message: str | None = None,
) -> ActivityRun:
    if outcome not in {"succeeded", "failed"}:
        raise ValidationError("outcome must be succeeded or failed.", error_code="bad_outcome")

    repo = WorkflowRepository(db)
    act = await repo.get_activity(activity_id)
    if act is None:
        raise NotFoundError("Activity not found.", error_code="activity_not_found")

    if act.status in TERMINAL:
        raise RejectedReportError(
            "Activity already terminal.",
            error_code="activity_terminal",
            details={"status": act.status},
        )
    if act.status != "running":
        raise RejectedReportError(
            f"Activity is {act.status}, expected running.",
            error_code="not_running",
        )
    if seq != act.expected_seq:
        raise RejectedReportError(
            "Report sequence is not next; duplicate or late report rejected.",
            error_code="bad_seq",
            details={"expected": act.expected_seq, "got": seq},
        )
    if not act.attempt_token or attempt_token != act.attempt_token:
        raise RejectedReportError(
            "Attempt token mismatch; stale worker rejected.",
            error_code="bad_token",
        )
    if act.worker_id and act.worker_id != worker_id:
        raise RejectedReportError(
            "Worker does not own this activity.",
            error_code="bad_worker",
        )

    from_status = act.status
    act.status = outcome
    act.expected_seq = seq + 1
    if output is not None:
        act.output_payload = output
    if error_message is not None:
        act.error_message = error_message
    if outcome == "failed":
        act.attempt += 1

    await repo.append_event(
        workflow_run_id=act.workflow_run_id,
        activity_id=act.id,
        activity_key=act.activity_key,
        from_status=from_status,
        to_status=outcome,
        payload={"worker_id": worker_id, "seq": seq},
    )

    if outcome == "failed" and act.attempt < act.max_attempts:
        act.status = "queued"
        act.attempt_token = None
        act.worker_id = None
        act.expected_seq = 1
        await repo.append_event(
            workflow_run_id=act.workflow_run_id,
            activity_id=act.id,
            activity_key=act.activity_key,
            from_status="failed",
            to_status="queued",
            payload={"retry": act.attempt},
        )
    else:
        await _on_activity_finished(db, act)

    await db.flush()
    await db.refresh(act)
    return act


async def _on_activity_finished(db: AsyncSession, finished: ActivityRun) -> None:
    repo = WorkflowRepository(db)
    run = await repo.get_run(finished.workflow_run_id)
    if run is None:
        return
    wf = await repo.get_definition(run.workflow_id)
    if wf is None:
        return
    graph = wf.graph
    by_key = {a.activity_key: a for a in run.activities}
    spec = graph["activities"][finished.activity_key]

    if finished.status == "failed":
        run.status = "failed"
        await db.flush()
        return

    # Notify parent control nodes
    await _maybe_complete_parents(db, run, graph, by_key, finished)

    # Advance next links (skip if this node is only a parallel/sequence child still gated)
    for nxt in spec.get("next") or []:
        child_spec = graph["activities"][nxt]
        if child_spec.get("type") == "parallel":
            # parallel itself is queued via normal next
            pass
        await _queue(db, by_key[nxt])

    if all(a.status in TERMINAL and a.status != "failed" for a in run.activities):
        run.status = "succeeded"
    await db.flush()


async def _maybe_complete_parents(
    db: AsyncSession,
    run: WorkflowRun,
    graph: dict[str, Any],
    by_key: dict[str, ActivityRun],
    finished: ActivityRun,
) -> None:
    for key, spec in graph["activities"].items():
        parent = by_key[key]
        if parent.status != "running":
            continue

        if spec["type"] == "parallel":
            branches = spec.get("branches") or []
            if finished.activity_key not in branches:
                continue
            if all(by_key[b].status == "succeeded" for b in branches):
                await _complete_control(db, parent, graph, by_key)

        elif spec["type"] == "sequence":
            children = spec.get("children") or []
            if finished.activity_key not in children:
                continue
            idx = children.index(finished.activity_key)
            if idx + 1 < len(children):
                await _queue(db, by_key[children[idx + 1]])
            else:
                await _complete_control(db, parent, graph, by_key)

        elif spec["type"] in {"retry", "mutex"}:
            then = spec.get("then")
            if then == finished.activity_key and finished.status == "succeeded":
                if spec["type"] == "mutex" and parent.mutex_name:
                    await release_mutex(
                        db, name=parent.mutex_name, fence_token=parent.attempt_token
                    )
                await _complete_control(db, parent, graph, by_key)

        elif spec["type"] == "switch":
            cases = spec.get("cases") or {}
            targets = set(str(v) for v in cases.values())
            if spec.get("default"):
                targets.add(str(spec["default"]))
            if finished.activity_key in targets and finished.status == "succeeded":
                await _complete_control(db, parent, graph, by_key)


async def _complete_control(
    db: AsyncSession,
    parent: ActivityRun,
    graph: dict[str, Any],
    by_key: dict[str, ActivityRun],
) -> None:
    from_status = parent.status
    parent.status = "succeeded"
    await WorkflowRepository(db).append_event(
        workflow_run_id=parent.workflow_run_id,
        activity_id=parent.id,
        activity_key=parent.activity_key,
        from_status=from_status,
        to_status="succeeded",
    )
    spec = graph["activities"][parent.activity_key]
    for nxt in spec.get("next") or []:
        await _queue(db, by_key[nxt])
    await db.flush()


def workflow_status_summary(run: WorkflowRun) -> dict[str, Any]:
    counts: dict[str, int] = {}
    for a in run.activities:
        counts[a.status] = counts.get(a.status, 0) + 1
    by_type: dict[str, dict[str, int]] = {}
    for a in run.activities:
        by_type.setdefault(a.activity_type, {})
        by_type[a.activity_type][a.status] = by_type[a.activity_type].get(a.status, 0) + 1
    return {
        "workflow_run_id": run.id,
        "status": run.status,
        "counts": counts,
        "by_type": by_type,
        "total_activities": len(run.activities),
    }
