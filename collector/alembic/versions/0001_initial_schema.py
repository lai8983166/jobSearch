"""Initial schema — company, job_posting, job_snapshot, collection_run.

Revision ID: 0001
Revises:
Create Date: 2025-07-20
"""
from __future__ import annotations

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "company",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=True),
        sa.Column("hq_city", sa.String(), nullable=True),
        sa.Column("cities", sa.JSON(), nullable=True),
        sa.Column("careers_url", sa.String(), nullable=True),
        sa.Column("adapter_type", sa.String(), nullable=False, server_default="self_built"),
        sa.Column("adapter_config", sa.JSON(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("name", name="uq_company_name"),
    )
    op.create_index("ix_company_name", "company", ["name"])

    op.create_table(
        "job_posting",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("company.id"), nullable=False),
        sa.Column("job_id_on_site", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("department", sa.String(), nullable=True),
        sa.Column("location", sa.String(), nullable=True),
        sa.Column("job_category", sa.String(), nullable=True),
        sa.Column("recruitment_type", sa.String(), nullable=True),
        sa.Column("employment_type", sa.String(), nullable=True),
        sa.Column("experience", sa.String(), nullable=True),
        sa.Column("education", sa.String(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("url", sa.String(), nullable=False),
        sa.Column("published_at", sa.Date(), nullable=True),
        sa.Column("published_at_source", sa.String(), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False),
        sa.Column("removed_at", sa.DateTime(), nullable=True),
        sa.Column("raw", sa.JSON(), nullable=True),
        sa.UniqueConstraint("company_id", "job_id_on_site", name="uq_job_company_site_id"),
    )
    op.create_index("ix_job_posting_company_id", "job_posting", ["company_id"])
    op.create_index(
        "idx_jobs_company_seen", "job_posting", ["company_id", "last_seen_at"]
    )
    op.create_index("idx_jobs_published", "job_posting", [sa.text("published_at DESC")])
    op.create_index("idx_jobs_location", "job_posting", ["location"])

    op.create_table(
        "job_snapshot",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "job_posting_id", sa.Integer(), sa.ForeignKey("job_posting.id"), nullable=False
        ),
        sa.Column("captured_at", sa.DateTime(), nullable=True),
        sa.Column("field_changes", sa.JSON(), nullable=True),
    )
    op.create_index("ix_job_snapshot_posting", "job_snapshot", ["job_posting_id"])

    op.create_table(
        "collection_run",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("company.id"), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("jobs_added", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("jobs_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("jobs_removed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("adapter_version", sa.String(), nullable=True),
    )
    op.create_index("ix_collection_run_company", "collection_run", ["company_id"])


def downgrade() -> None:
    op.drop_index("ix_collection_run_company", table_name="collection_run")
    op.drop_table("collection_run")
    op.drop_index("ix_job_snapshot_posting", table_name="job_snapshot")
    op.drop_table("job_snapshot")
    op.drop_index("idx_jobs_location", table_name="job_posting")
    op.drop_index("idx_jobs_published", table_name="job_posting")
    op.drop_index("idx_jobs_company_seen", table_name="job_posting")
    op.drop_index("ix_job_posting_company_id", table_name="job_posting")
    op.drop_table("job_posting")
    op.drop_index("ix_company_name", table_name="company")
    op.drop_table("company")
