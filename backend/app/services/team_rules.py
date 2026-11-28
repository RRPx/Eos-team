
from collections import defaultdict
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Team,
    Measurable,
    Score,
    Todo,
    Rock,
    Milestone,
    Issue,
)

from app.rules.clock import scorecard_weeks
from app.rules.measurables import measurable_status
from app.rules.todos import weekly_completion, is_overdue
from app.rules.rocks import rock_summary
from app.rules.issues import issue_order_ids


def calculate_team_rules(
    db: Session,
    team_id: str,
    now: datetime,
) -> dict:
    """
    Calculate one team's business-rule results.

    Reads PostgreSQL records but does not modify them.
    Reuses the shared pure business-rule functions.
    """

    # 1. Verify the team exists.
    team = db.get(Team, team_id)

    if team is None:
        raise ValueError(f"Unknown team: {team_id}")

    weeks = scorecard_weeks(now)

    # 2. Load the team's Measurables and scores.
    measurables = db.scalars(
        select(Measurable)
        .where(Measurable.team_id == team_id)
        .order_by(Measurable.id)
    ).all()

    scores = db.scalars(
        select(Score)
        .join(
            Measurable,
            Score.measurable_id == Measurable.id,
        )
        .where(Measurable.team_id == team_id)
        .where(Score.week_start.in_(weeks))
    ).all()

    score_lookup = {
        (score.measurable_id, score.week_start): score.value
        for score in scores
    }

    measurable_results = {}

    for measurable in measurables:
        weekly_results = {}

        for week in weeks:
            value = score_lookup.get(
                (measurable.id, week)
            )

            weekly_results[week.isoformat()] = (
                measurable_status(
                    score=value,
                    goal=measurable.goal,
                    week_start=week,
                    now=now,
                )
            )

        measurable_results[measurable.id] = weekly_results

    # 3. Load To-Dos once.
    todos = db.scalars(
        select(Todo)
        .where(Todo.team_id == team_id)
    ).all()

    completion_results = {
        week.isoformat(): weekly_completion(todos, week)
        for week in weeks
    }

    overdue_ids = sorted(
        todo.id
        for todo in todos
        if is_overdue(todo, now)
    )

    # 4. Load Rocks and their Milestones.
    rocks = db.scalars(
        select(Rock)
        .where(Rock.team_id == team_id)
        .order_by(Rock.id)
    ).all()

    rock_ids = [rock.id for rock in rocks]

    milestones_by_rock = defaultdict(list)

    if rock_ids:
        milestones = db.scalars(
            select(Milestone)
            .where(Milestone.rock_id.in_(rock_ids))
        ).all()

        for milestone in milestones:
            milestones_by_rock[milestone.rock_id].append(
                milestone
            )

    rock_results = {
        rock.id: rock_summary(
            rock,
            milestones_by_rock[rock.id],
            now,
        )
        for rock in rocks
    }

    # 5. Load and order unsolved Issues.
    issues = db.scalars(
        select(Issue)
        .where(Issue.team_id == team_id)
        .where(Issue.solved_at.is_(None))
    ).all()

    ordered_issue_ids = issue_order_ids(issues)

    # 6. Return the shared calculated structure.
    return {
        "measurable_status": measurable_results,
        "todo_completion": completion_results,
        "overdue_todos": overdue_ids,
        "rocks": rock_results,
        "issue_order": ordered_issue_ids,
    }
