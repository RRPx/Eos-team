"""Record Issue resolutions in the exact meeting where they occurred.

Revision ID: d0e50001a003
Revises: c9d40001a002

Existing rows remain untouched; never guess historical associations
from fixed assessment timestamps.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d0e50001a003"
down_revision: Union[str, None] = "c9d40001a002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "issues",
        sa.Column("solved_in_meeting_id", sa.String(50), nullable=True),
    )
    op.create_foreign_key(
        "fk_issue_solved_meeting_same_team",
        "issues",
        "meetings",
        ["solved_in_meeting_id", "team_id"],
        ["id", "team_id"],
    )
    op.create_index(
        "ix_issue_solved_in_meeting_id",
        "issues",
        ["solved_in_meeting_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_issue_solved_in_meeting_id", table_name="issues")
    op.drop_constraint(
        "fk_issue_solved_meeting_same_team",
        "issues",
        type_="foreignkey",
    )
    op.drop_column("issues", "solved_in_meeting_id")
