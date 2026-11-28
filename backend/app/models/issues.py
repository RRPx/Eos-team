
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Issue(Base):
    __tablename__ = "issues"

    id: Mapped[str] = mapped_column(
        String(50), primary_key=True
    )

    team_id: Mapped[str] = mapped_column(
        ForeignKey("teams.id"), nullable=False
    )

    title: Mapped[str] = mapped_column(String(255))

    owner_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )

    priority: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    solved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    resolution_note: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    # Exact meeting where the Issue was solved; independent of APP_NOW.
    solved_in_meeting_id: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )

    source_measurable_id: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )

    source_week_start: Mapped[date | None] = mapped_column(
        Date, nullable=True
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["solved_in_meeting_id", "team_id"],
            ["meetings.id", "meetings.team_id"],
            name="fk_issue_solved_meeting_same_team",
        ),
        CheckConstraint(
            "priority IS NULL OR priority BETWEEN 1 AND 5",
            name="ck_issue_priority",
        ),

        CheckConstraint(
            "length(btrim(title)) > 0",
            name="ck_issue_title_not_blank",
        ),

        CheckConstraint(
            "(source_measurable_id IS NULL) = "
            "(source_week_start IS NULL)",
            name="ck_issue_source_pair",
        ),

        CheckConstraint(
            "solved_at IS NULL OR "
            "(resolution_note IS NOT NULL AND "
            "length(btrim(resolution_note)) > 0)",
            name="ck_issue_resolution_note",
        ),

        ForeignKeyConstraint(
            ["source_measurable_id", "team_id"],
            ["measurables.id", "measurables.team_id"],
            name="fk_issue_source_same_team",
        ),

        UniqueConstraint(
            "id", "team_id",
            name="uq_issue_id_team",
        ),

        Index(
            "uq_unsolved_issue_measurable_week",
            "source_measurable_id",
            "source_week_start",
            unique=True,
            postgresql_where=text(
                "solved_at IS NULL "
                "AND source_measurable_id IS NOT NULL"
            ),
        ),

        Index(
            "ix_issues_team_unsolved",
            "team_id",
            "solved_at",
        ),
    )
