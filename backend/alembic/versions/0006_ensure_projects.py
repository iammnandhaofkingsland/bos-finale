"""Ensure projects tables exist even if an earlier DB reached 0005 without 0004_projects.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-13 15:50:00
"""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

JSONT = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def _ensure_index(insp, table: str, name: str, cols: list[str]) -> None:
    if name not in {ix["name"] for ix in insp.get_indexes(table)}:
        op.create_index(name, table, cols)


def _ensure_columns(insp, table: str, cols: list[sa.Column]) -> None:
    have = {c["name"] for c in insp.get_columns(table)}
    for col in cols:
        if col.name not in have:
            op.add_column(table, col)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    if "projects" not in tables:
        op.create_table(
            "projects",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("business_id", sa.Uuid(), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("aliases", JSONT, nullable=False),
            sa.Column("client_id", sa.Uuid(), nullable=True),
            sa.Column("location", sa.String(length=120), nullable=True),
            sa.Column("budget", sa.Numeric(precision=14, scale=2), nullable=True),
            sa.Column("progress", sa.Numeric(precision=5, scale=2), nullable=False),
            sa.Column("stage", sa.String(length=40), nullable=True),
            sa.Column("status", sa.String(length=12), nullable=False),
            sa.Column("start_date", sa.Date(), nullable=True),
            sa.Column("due_date", sa.Date(), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("meta", JSONT, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["client_id"], ["parties.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    else:
        _ensure_columns(insp, "projects", [
            sa.Column("aliases", JSONT, nullable=False, server_default=sa.text("'[]'")),
            sa.Column("client_id", sa.Uuid(), nullable=True),
            sa.Column("location", sa.String(length=120), nullable=True),
            sa.Column("budget", sa.Numeric(precision=14, scale=2), nullable=True),
            sa.Column("progress", sa.Numeric(precision=5, scale=2), nullable=False, server_default="0"),
            sa.Column("stage", sa.String(length=40), nullable=True),
            sa.Column("status", sa.String(length=12), nullable=False, server_default="active"),
            sa.Column("start_date", sa.Date(), nullable=True),
            sa.Column("due_date", sa.Date(), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("meta", JSONT, nullable=False, server_default=sa.text("'{}'")),
        ])
    insp = sa.inspect(bind)
    _ensure_index(insp, "projects", "ix_projects_business_id", ["business_id"])
    _ensure_index(insp, "projects", "ix_projects_created_at", ["created_at"])

    if "project_stock" not in tables:
        op.create_table(
            "project_stock",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("business_id", sa.Uuid(), nullable=False),
            sa.Column("project_id", sa.Uuid(), nullable=False),
            sa.Column("item_id", sa.Uuid(), nullable=False),
            sa.Column("planned", sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column("sent", sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column("used", sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column("returned", sa.Numeric(precision=14, scale=3), nullable=False),
            sa.Column("cost", sa.Numeric(precision=14, scale=2), nullable=False),
            sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["item_id"], ["items.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("project_id", "item_id", name="uq_project_stock_item"),
        )
    else:
        _ensure_columns(insp, "project_stock", [
            sa.Column("planned", sa.Numeric(precision=14, scale=3), nullable=False, server_default="0"),
            sa.Column("sent", sa.Numeric(precision=14, scale=3), nullable=False, server_default="0"),
            sa.Column("used", sa.Numeric(precision=14, scale=3), nullable=False, server_default="0"),
            sa.Column("returned", sa.Numeric(precision=14, scale=3), nullable=False, server_default="0"),
            sa.Column("cost", sa.Numeric(precision=14, scale=2), nullable=False, server_default="0"),
        ])
    insp = sa.inspect(bind)
    _ensure_index(insp, "project_stock", "ix_project_stock_business_id", ["business_id"])
    _ensure_index(insp, "project_stock", "ix_project_stock_project_id", ["project_id"])
    _ensure_index(insp, "project_stock", "ix_project_stock_item_id", ["item_id"])

    if "project_logs" not in tables:
        op.create_table(
            "project_logs",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("business_id", sa.Uuid(), nullable=False),
            sa.Column("project_id", sa.Uuid(), nullable=False),
            sa.Column("kind", sa.String(length=12), nullable=False),
            sa.Column("item_id", sa.Uuid(), nullable=True),
            sa.Column("qty", sa.Numeric(precision=14, scale=3), nullable=True),
            sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=True),
            sa.Column("progress", sa.Numeric(precision=5, scale=2), nullable=True),
            sa.Column("stage", sa.String(length=40), nullable=True),
            sa.Column("note", sa.String(length=200), nullable=True),
            sa.Column("command_id", sa.Uuid(), nullable=True),
            sa.Column("voided", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["item_id"], ["items.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    else:
        _ensure_columns(insp, "project_logs", [
            sa.Column("item_id", sa.Uuid(), nullable=True),
            sa.Column("qty", sa.Numeric(precision=14, scale=3), nullable=True),
            sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=True),
            sa.Column("progress", sa.Numeric(precision=5, scale=2), nullable=True),
            sa.Column("stage", sa.String(length=40), nullable=True),
            sa.Column("note", sa.String(length=200), nullable=True),
            sa.Column("command_id", sa.Uuid(), nullable=True),
            sa.Column("voided", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        ])
    insp = sa.inspect(bind)
    _ensure_index(insp, "project_logs", "ix_project_logs_business_id", ["business_id"])
    _ensure_index(insp, "project_logs", "ix_project_logs_project_id", ["project_id"])
    _ensure_index(insp, "project_logs", "ix_project_logs_command_id", ["command_id"])
    _ensure_index(insp, "project_logs", "ix_project_logs_created_at", ["created_at"])


def downgrade() -> None:
    pass
