"""Persist facilitator-controlled current Issue for Level 10 meetings.

Revision ID: c9d40001a002
Revises: b8c30001a001
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c9d40001a002"
down_revision: Union[str, None] = "b8c30001a001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "meetings",
        sa.Column("current_issue_id", sa.String(50), nullable=True),
    )
    op.create_foreign_key(
        "fk_meeting_focused_issue_same_team",
        "meetings",
        "issues",
        ["current_issue_id", "team_id"],
        ["id", "team_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_meeting_focused_issue_same_team",
        "meetings",
        type_="foreignkey",
    )
    op.drop_column("meetings", "current_issue_id")
