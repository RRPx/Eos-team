
from datetime import date

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Rock(Base):
    __tablename__ = "rocks"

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
    quarter: Mapped[str] = mapped_column(String(7))
    status: Mapped[str] = mapped_column(String(30))

    milestones: Mapped[list["Milestone"]] = relationship(
        back_populates="rock"
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('on_track', 'off_track', 'complete')",
            name="ck_rock_status",
        ),
        UniqueConstraint(
            "id", "team_id",
            name="uq_rock_id_team",
        ),
    )


class Milestone(Base):
    __tablename__ = "milestones"

    id: Mapped[str] = mapped_column(
        String(50), primary_key=True
    )
    rock_id: Mapped[str] = mapped_column(
        ForeignKey("rocks.id"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255))
    due_date: Mapped[date] = mapped_column(Date)
    done: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    rock: Mapped["Rock"] = relationship(
        back_populates="milestones"
    )
