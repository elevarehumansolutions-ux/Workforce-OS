"""Keep which suggested owner a manager took, so the ranking can be judged after a few weeks.

Revision ID: a6d2f81c5b39
Revises: c3f9a5d81e62
Create Date: 2026-12-02 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'a6d2f81c5b39'
down_revision: Union[str, Sequence[str], None] = 'c3f9a5d81e62'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('triage_choices',
    sa.Column('organization_id', sa.UUID(), nullable=False),
    sa.Column('task_id', sa.UUID(), nullable=False),
    sa.Column('chosen_by_user_id', sa.UUID(), nullable=False),
    sa.Column('chosen_employee_id', sa.UUID(), nullable=False),
    sa.Column('shown_employee_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('rank_of_chosen', sa.Integer(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('rank_of_chosen IS NULL OR rank_of_chosen BETWEEN 1 AND 3', name='check_triage_choice_rank_between_1_and_3'),
    sa.ForeignKeyConstraint(['chosen_by_user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['chosen_employee_id'], ['employees.id'], ),
    sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ),
    sa.ForeignKeyConstraint(['task_id'], ['tasks.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_triage_choices_organization_id'), 'triage_choices', ['organization_id'], unique=False)

    # RLS is the only hand-added part: every row is scoped to the caller's organization.
    op.execute("ALTER TABLE triage_choices ENABLE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON triage_choices
        USING (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        WITH CHECK (organization_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON triage_choices")
    op.drop_index(op.f('ix_triage_choices_organization_id'), table_name='triage_choices')
    op.drop_table('triage_choices')
