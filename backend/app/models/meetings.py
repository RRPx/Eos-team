
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Meeting(Base):
    __tablename__ = "meetings"

    id: Mapped[str] = mapped_column(
        String(50), primary_key=True
    )

    team_id: Mapped[str] = mapped_column(
        ForeignKey("teams.id"), nullable=False
    )

    facilitator_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )

    section: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="scorecard",
    )

    # Assessment/business timestamps.
    # These continue to use APP_NOW for deterministic rules.
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    section_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Real-time timer anchor.
    # Uses the actual UTC clock and is updated whenever
    # the facilitator advances to another section.
    #
    # Nullable for existing seeded and historical meetings.
    live_section_started_at: Mapped[datetime | None] = (
        mapped_column(
            DateTime(timezone=True),
            nullable=True,
        )
    )

    # Facilitator-controlled Issue currently discussed in IDS.
    # Nullable for seeded meetings and when no Issue is focused.
    current_issue_id: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["current_issue_id", "team_id"],
            ["issues.id", "issues.team_id"],
            name="fk_meeting_focused_issue_same_team",
        ),

        CheckConstraint(
            "section IN ('scorecard', 'ids', 'conclude')",
            name="ck_meeting_section",
        ),

        CheckConstraint(
            "section_started_at >= started_at",
            name="ck_meeting_section_time",
        ),

        CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="ck_meeting_end_time",
        ),

        UniqueConstraint(
            "id",
            "team_id",
            name="uq_meeting_id_team",
        ),

        Index(
            "uq_one_active_meeting_per_team",
            "team_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
    )


class MeetingAttendee(Base):
    __tablename__ = "meeting_attendees"

    meeting_id: Mapped[str] = mapped_column(
        ForeignKey("meetings.id"),
        primary_key=True,
    )

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
        primary_key=True,
    )

    joined_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class MeetingRating(Base):
    __tablename__ = "meeting_ratings"

    meeting_id: Mapped[str] = mapped_column(
        String(50), primary_key=True
    )

    user_id: Mapped[str] = mapped_column(
        String(50), primary_key=True
    )

    rating: Mapped[int] = mapped_column(
        Integer, nullable=False
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["meeting_id", "user_id"],
            [
                "meeting_attendees.meeting_id",
                "meeting_attendees.user_id",
            ],
            name="fk_rating_attendee",
        ),

        CheckConstraint(
            "rating BETWEEN 1 AND 10",
            name="ck_meeting_rating_range",
        ),
    )


class MeetingSnapshot(Base):
    __tablename__ = "meeting_snapshots"

    meeting_id: Mapped[str] = mapped_column(
        ForeignKey("meetings.id"),
        primary_key=True,
    )

    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    summary: Mapped[dict] = mapped_column(
        JSONB, nullable=False
    )
