"""Add probe_result table.

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-21
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "probe_result",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("company.id"), nullable=False),
        sa.Column("probed_at", sa.DateTime(), nullable=True),
        sa.Column("careers_url_checked", sa.String(), nullable=True),
        sa.Column("ats_detected", sa.String(), nullable=True),
        sa.Column("api_accessible", sa.Boolean(), nullable=True),
        sa.Column("job_count_estimate", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("beijing_sde_estimate", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("value_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recommendation", sa.String(), nullable=False, server_default="maybe"),
        sa.Column("skip_reason", sa.String(), nullable=True),
        sa.Column("notes", sa.String(), nullable=True),
    )
    op.create_index("ix_probe_result_company_id", "probe_result", ["company_id"])
    op.create_index("ix_probe_result_probed_at", "probe_result", ["probed_at"])


def downgrade() -> None:
    op.drop_index("ix_probe_result_probed_at", table_name="probe_result")
    op.drop_index("ix_probe_result_company_id", table_name="probe_result")
    op.drop_table("probe_result")
