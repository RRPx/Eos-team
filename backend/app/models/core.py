
from datetime import date

from decimal import Decimal
from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[str] = mapped_column(
        String(50), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(200))
    timezone: Mapped[str] = mapped_column(String(100))


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[str] = mapped_column(
        String(50), primary_key=True
    )
    company_id: Mapped[str] = mapped_column(
        ForeignKey("companies.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200))

    company: Mapped["Company"] = relationship()


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(50), primary_key=True
    )
    company_id: Mapped[str] = mapped_column(
        ForeignKey("companies.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(30))

    __table_args__ = (
        UniqueConstraint(
            "company_id", "email",
            name="uq_user_company_email",
        ),
        CheckConstraint(
            "role IN ('admin', 'team_member', 'observer')",
            name="ck_user_role",
        ),
    )


class TeamMembership(Base):
    __tablename__ = "team_memberships"

    team_id: Mapped[str] = mapped_column(
        ForeignKey("teams.id"),
        primary_key=True,
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"),
        primary_key=True,
    )

    team: Mapped["Team"] = relationship()
    user: Mapped["User"] = relationship()


class Measurable(Base):
    __tablename__ = "measurables"

    id: Mapped[str] = mapped_column(
        String(50), primary_key=True
    )
    team_id: Mapped[str] = mapped_column(
        ForeignKey("teams.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200))
    owner_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    unit: Mapped[str] = mapped_column(String(30))
    goal: Mapped[dict] = mapped_column(JSONB, nullable=False)

    __table_args__ = (
        UniqueConstraint(
            "id", "team_id",
            name="uq_measurable_id_team",
        ),
    )


class Score(Base):
    __tablename__ = "scores"

    measurable_id: Mapped[str] = mapped_column(
        ForeignKey("measurables.id"),
        primary_key=True,
    )
    week_start: Mapped[date] = mapped_column(
        Date, primary_key=True
    )
    value: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False
    )

    __table_args__ = (
        Index("ix_scores_week_start", "week_start"),
    )
