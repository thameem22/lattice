"""initial lattice schema

Revision ID: 0001
Revises:
Create Date: 2026-04-11
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JsonType = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "plan_definition",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("graph", JsonType, nullable=False),
        sa.Column("raw_yaml", sa.Text(), nullable=False),
        sa.Column("created_by", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name", "version", name="uq_plan_name_version"),
    )
    op.create_index("ix_plan_definition_name", "plan_definition", ["name"])

    op.create_table(
        "run",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("plan_id", sa.String(64), sa.ForeignKey("plan_definition.id"), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("input_payload", JsonType, nullable=True),
        sa.Column("created_by", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("replay_cursor", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_run_plan_id", "run", ["plan_id"])
    op.create_index("ix_run_status", "run", ["status"])

    op.create_table(
        "step_run",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("run_id", sa.String(64), sa.ForeignKey("run.id", ondelete="CASCADE"), nullable=False),
        sa.Column("step_key", sa.String(128), nullable=False),
        sa.Column("step_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("expected_seq", sa.Integer(), nullable=False),
        sa.Column("fence_token", sa.String(64), nullable=True),
        sa.Column("worker_id", sa.String(128), nullable=True),
        sa.Column("lease_name", sa.String(128), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("output_payload", JsonType, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("run_id", "step_key", name="uq_run_step_key"),
    )
    op.create_index("ix_step_run_run_id", "step_run", ["run_id"])
    op.create_index("ix_step_run_step_key", "step_run", ["step_key"])
    op.create_index("ix_step_run_status", "step_run", ["status"])

    op.create_table(
        "lease",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("holder_run_id", sa.String(64), nullable=True),
        sa.Column("holder_step_id", sa.String(64), nullable=True),
        sa.Column("holder_worker_id", sa.String(128), nullable=True),
        sa.Column("fence_token", sa.String(64), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name", name="uq_lease_name"),
    )
    op.create_index("ix_lease_name", "lease", ["name"])
    op.create_index("ix_lease_holder_run_id", "lease", ["holder_run_id"])

    op.create_table(
        "replay_event",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("run_id", sa.String(64), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("payload", JsonType, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_replay_event_run_id", "replay_event", ["run_id"])

    op.create_table(
        "transition",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("run_id", sa.String(64), nullable=False),
        sa.Column("step_id", sa.String(64), nullable=False),
        sa.Column("step_key", sa.String(128), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_transition_run_id", "transition", ["run_id"])
    op.create_index("ix_transition_step_id", "transition", ["step_id"])
    op.create_index("ix_transition_to_status", "transition", ["to_status"])
    op.create_index("ix_transition_created_at", "transition", ["created_at"])


def downgrade() -> None:
    op.drop_table("transition")
    op.drop_table("replay_event")
    op.drop_table("lease")
    op.drop_table("step_run")
    op.drop_table("run")
    op.drop_table("plan_definition")
