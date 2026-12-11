"""workflow activities schema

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
        "workflow_definition",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("graph", JsonType, nullable=False),
        sa.Column("raw_yaml", sa.Text(), nullable=False),
        sa.Column("created_by", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name", "version", name="uq_workflow_name_version"),
    )
    op.create_index("ix_workflow_definition_name", "workflow_definition", ["name"])

    op.create_table(
        "workflow_run",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("workflow_id", sa.String(64), sa.ForeignKey("workflow_definition.id"), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("input_payload", JsonType, nullable=True),
        sa.Column("context_payload", JsonType, nullable=True),
        sa.Column("idempotency_key", sa.String(128), nullable=True, unique=True),
        sa.Column("created_by", sa.String(128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_workflow_run_workflow_id", "workflow_run", ["workflow_id"])
    op.create_index("ix_workflow_run_status", "workflow_run", ["status"])

    op.create_table(
        "activity_run",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("workflow_run_id", sa.String(64), sa.ForeignKey("workflow_run.id", ondelete="CASCADE"), nullable=False),
        sa.Column("activity_key", sa.String(128), nullable=False),
        sa.Column("activity_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("config", JsonType, nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("expected_seq", sa.Integer(), nullable=False),
        sa.Column("attempt_token", sa.String(64), nullable=True),
        sa.Column("worker_id", sa.String(128), nullable=True),
        sa.Column("mutex_name", sa.String(128), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("output_payload", JsonType, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("workflow_run_id", "activity_key", name="uq_run_activity_key"),
    )
    op.create_index("ix_activity_run_workflow_run_id", "activity_run", ["workflow_run_id"])
    op.create_index("ix_activity_run_activity_key", "activity_run", ["activity_key"])
    op.create_index("ix_activity_run_activity_type", "activity_run", ["activity_type"])
    op.create_index("ix_activity_run_status", "activity_run", ["status"])

    op.create_table(
        "mutex_lease",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("holder_run_id", sa.String(64), nullable=True),
        sa.Column("holder_activity_id", sa.String(64), nullable=True),
        sa.Column("holder_worker_id", sa.String(128), nullable=True),
        sa.Column("fence_token", sa.String(64), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name", name="uq_mutex_name"),
    )
    op.create_index("ix_mutex_lease_name", "mutex_lease", ["name"])
    op.create_index("ix_mutex_lease_holder_run_id", "mutex_lease", ["holder_run_id"])

    op.create_table(
        "activity_event",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("workflow_run_id", sa.String(64), nullable=False),
        sa.Column("activity_id", sa.String(64), nullable=False),
        sa.Column("activity_key", sa.String(128), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("payload", JsonType, nullable=True),
    )
    op.create_index("ix_activity_event_workflow_run_id", "activity_event", ["workflow_run_id"])
    op.create_index("ix_activity_event_activity_id", "activity_event", ["activity_id"])
    op.create_index("ix_activity_event_to_status", "activity_event", ["to_status"])
    op.create_index("ix_activity_event_created_at", "activity_event", ["created_at"])


def downgrade() -> None:
    op.drop_table("activity_event")
    op.drop_table("mutex_lease")
    op.drop_table("activity_run")
    op.drop_table("workflow_run")
    op.drop_table("workflow_definition")
