from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from app.core.exceptions import RejectedReportError
from app.engine.state_machine import TERMINAL, can_transition
from app.models.run import StepRun


@dataclass
class ReportInput:
    step_id: str
    worker_id: str
    fence_token: str
    seq: int
    to_status: str
    output: dict | None = None
    error_message: str | None = None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def accept_report(step: StepRun, report: ReportInput, *, lease_expired: bool = False) -> StepRun:
    """Apply a worker status report only if it is next in sequence and fenced.

    Rejects duplicates, late reports, wrong fence (dead/stale worker), and illegal transitions.
    """
    if step.status in TERMINAL:
        raise RejectedReportError(
            "Step already terminal; report ignored.",
            error_code="step_terminal",
            details={"status": step.status, "seq": report.seq},
        )

    if report.seq != step.expected_seq:
        raise RejectedReportError(
            "Report sequence is not next; duplicate or late report rejected.",
            error_code="bad_seq",
            details={"expected": step.expected_seq, "got": report.seq},
        )

    if not step.fence_token or report.fence_token != step.fence_token:
        raise RejectedReportError(
            "Fence token mismatch; stale or dead worker report rejected.",
            error_code="bad_fence",
            details={"step_id": step.id},
        )

    if step.worker_id and report.worker_id != step.worker_id:
        raise RejectedReportError(
            "Worker id does not own this step.",
            error_code="bad_worker",
            details={"expected": step.worker_id, "got": report.worker_id},
        )

    if lease_expired:
        raise RejectedReportError(
            "Lease expired; worker is considered dead.",
            error_code="lease_expired",
            details={"step_id": step.id},
        )

    if report.to_status not in {"running", "succeeded", "failed"}:
        raise RejectedReportError(
            f"Unsupported report status '{report.to_status}'.",
            error_code="bad_status",
        )

    # queued → running is first report after claim; running → terminal thereafter
    if not can_transition(step.status, report.to_status):
        raise RejectedReportError(
            f"Illegal transition {step.status} → {report.to_status}.",
            error_code="illegal_transition",
            details={"from": step.status, "to": report.to_status},
        )

    step.status = report.to_status
    step.expected_seq = report.seq + 1
    step.updated_at = _now()
    if report.output is not None:
        step.output_payload = report.output
    if report.error_message is not None:
        step.error_message = report.error_message
    if report.to_status == "failed":
        step.attempt += 1
    return step
