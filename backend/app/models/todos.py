
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Todo(Base):
    __tablename__ = "todos"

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

    due_date: Mapped[date] = mapped_column(
        Date, nullable=False
    )

    done_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    source_issue_id: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )

    created_in_meeting_id: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )

    __table_args__ = (
        CheckConstraint(
            "length(btrim(title)) > 0",
            name="ck_todo_title_not_blank",
        ),

        ForeignKeyConstraint(
            ["source_issue_id", "team_id"],
            ["issues.id", "issues.team_id"],
            name="fk_todo_issue_same_team",
        ),

        ForeignKeyConstraint(
            ["created_in_meeting_id", "team_id"],
            ["meetings.id", "meetings.team_id"],
            name="fk_todo_meeting_same_team",
        ),

        Index(
            "ix_todos_team_due_date",
            "team_id",
            "due_date",
        ),
    )
