
"""Add real-time section timer anchor to meetings.

Revision ID: b8c30001a001
Revises: 673996c7fe25

Existing meetings retain their original assessment timestamps.
The live timer anchor is nullable to preserve seeded history.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b8c30001a001"

down_revision: Union[str, None] = "673996c7fe25"

branch_labels: Union[str, Sequence[str], None] = None

depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "meetings",
        sa.Column(
            "live_section_started_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column(
        "meetings",
        "live_section_started_at",
    )
