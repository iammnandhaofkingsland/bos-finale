"""Projects and sites: material sent to a site, used there, returned, planned, and progress said out loud

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-12 21:30:00
"""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None

JSONT = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql')


def upgrade() -> None:
    op.create_table('projects',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('business_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('aliases', JSONT, nullable=False),
    sa.Column('client_id', sa.Uuid(), nullable=True),
    sa.Column('location', sa.String(length=120), nullable=True),
    sa.Column('budget', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('progress', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('stage', sa.String(length=40), nullable=True),
    sa.Column('status', sa.String(length=12), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=True),
    sa.Column('due_date', sa.Date(), nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('meta', JSONT, nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['client_id'], ['parties.id']),
    sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_projects_business_id', 'projects', ['business_id'])
    op.create_index('ix_projects_created_at', 'projects', ['created_at'])

    op.create_table('project_stock',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('business_id', sa.Uuid(), nullable=False),
    sa.Column('project_id', sa.Uuid(), nullable=False),
    sa.Column('item_id', sa.Uuid(), nullable=False),
    sa.Column('planned', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('sent', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('used', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('returned', sa.Numeric(precision=14, scale=3), nullable=False),
    sa.Column('cost', sa.Numeric(precision=14, scale=2), nullable=False),
    sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['item_id'], ['items.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('project_id', 'item_id', name='uq_project_stock_item'))
    op.create_index('ix_project_stock_business_id', 'project_stock', ['business_id'])
    op.create_index('ix_project_stock_project_id', 'project_stock', ['project_id'])
    op.create_index('ix_project_stock_item_id', 'project_stock', ['item_id'])

    op.create_table('project_logs',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('business_id', sa.Uuid(), nullable=False),
    sa.Column('project_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.String(length=12), nullable=False),
    sa.Column('item_id', sa.Uuid(), nullable=True),
    sa.Column('qty', sa.Numeric(precision=14, scale=3), nullable=True),
    sa.Column('amount', sa.Numeric(precision=14, scale=2), nullable=True),
    sa.Column('progress', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('stage', sa.String(length=40), nullable=True),
    sa.Column('note', sa.String(length=200), nullable=True),
    sa.Column('command_id', sa.Uuid(), nullable=True),
    sa.Column('voided', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['item_id'], ['items.id']),
    sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_project_logs_business_id', 'project_logs', ['business_id'])
    op.create_index('ix_project_logs_project_id', 'project_logs', ['project_id'])
    op.create_index('ix_project_logs_command_id', 'project_logs', ['command_id'])
    op.create_index('ix_project_logs_created_at', 'project_logs', ['created_at'])


def downgrade() -> None:
    op.drop_table('project_logs')
    op.drop_table('project_stock')
    op.drop_table('projects')
