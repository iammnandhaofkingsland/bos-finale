"""Machine floor: machines on a floor plan, who gets told, issues said at the machine, and each issue's timeline

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-13 09:00:00
"""
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None

JSONT = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql')


def _base():
    return [sa.Column('id', sa.Uuid(), nullable=False),
            sa.Column('business_id', sa.Uuid(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False)]


def upgrade() -> None:
    op.create_table('machines', *_base(),
                    sa.Column('code', sa.String(20), nullable=False), sa.Column('name', sa.String(120), nullable=False),
                    sa.Column('kind', sa.String(40), nullable=False), sa.Column('zone', sa.String(60), nullable=True),
                    sa.Column('aliases', JSONT, nullable=False), sa.Column('pos_x', sa.Integer(), nullable=False),
                    sa.Column('pos_y', sa.Integer(), nullable=False), sa.Column('status', sa.String(16), nullable=False),
                    sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'), sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_machines_business_id', 'machines', ['business_id'])
    op.create_index('ix_machines_created_at', 'machines', ['created_at'])
    op.create_table('floor_contacts', *_base(),
                    sa.Column('name', sa.String(120), nullable=False), sa.Column('role', sa.String(20), nullable=False),
                    sa.Column('phone', sa.String(20), nullable=True), sa.Column('skills', JSONT, nullable=False),
                    sa.Column('active', sa.Boolean(), nullable=False),
                    sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'), sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_floor_contacts_business_id', 'floor_contacts', ['business_id'])
    op.create_index('ix_floor_contacts_created_at', 'floor_contacts', ['created_at'])
    op.create_table('machine_issues', *_base(),
                    sa.Column('machine_id', sa.Uuid(), nullable=True), sa.Column('number', sa.String(20), nullable=False),
                    sa.Column('category', sa.String(20), nullable=False), sa.Column('severity', sa.String(10), nullable=False),
                    sa.Column('status', sa.String(14), nullable=False), sa.Column('text', sa.Text(), nullable=False),
                    sa.Column('reported_by', sa.String(120), nullable=True), sa.Column('assigned_id', sa.Uuid(), nullable=True),
                    sa.Column('level', sa.Integer(), nullable=False), sa.Column('sla_minutes', sa.Integer(), nullable=False),
                    sa.Column('acked_at', sa.DateTime(timezone=True), nullable=True),
                    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
                    sa.Column('command_id', sa.Uuid(), nullable=True), sa.Column('meta', JSONT, nullable=False),
                    sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'),
                    sa.ForeignKeyConstraint(['machine_id'], ['machines.id'], ondelete='SET NULL'),
                    sa.ForeignKeyConstraint(['assigned_id'], ['floor_contacts.id'], ondelete='SET NULL'), sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_machine_issues_business_id', 'machine_issues', ['business_id'])
    op.create_index('ix_machine_issues_machine_id', 'machine_issues', ['machine_id'])
    op.create_index('ix_machine_issues_created_at', 'machine_issues', ['created_at'])
    op.create_table('issue_events',
                    sa.Column('id', sa.Uuid(), nullable=False), sa.Column('issue_id', sa.Uuid(), nullable=False),
                    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
                    sa.Column('kind', sa.String(14), nullable=False), sa.Column('who', sa.String(120), nullable=True),
                    sa.Column('role', sa.String(20), nullable=True), sa.Column('channel', sa.String(20), nullable=True),
                    sa.Column('detail', sa.String(300), nullable=True),
                    sa.ForeignKeyConstraint(['issue_id'], ['machine_issues.id'], ondelete='CASCADE'), sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_issue_events_issue_id', 'issue_events', ['issue_id'])
    op.create_index('ix_issue_events_created_at', 'issue_events', ['created_at'])


def downgrade() -> None:
    op.drop_table('issue_events')
    op.drop_table('machine_issues')
    op.drop_table('floor_contacts')
    op.drop_table('machines')
