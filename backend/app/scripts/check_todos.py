
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import Todo
from app.rules.clock import (
    app_now,
    last_closed_week_start,
)
from app.rules.todos import (
    is_overdue,
    weekly_completion,
)


def main():
    now = app_now()
    week = last_closed_week_start(now)

    with SessionLocal() as db:
        todos = db.scalars(
            select(Todo).where(
                Todo.team_id == "team_lead"
            )
        ).all()

        completion = weekly_completion(todos, week)

        overdue_ids = sorted(
            todo.id
            for todo in todos
            if is_overdue(todo, now)
        )

    print(f"Last closed week: {week}")
    print(f"Completion: {completion}")
    print(f"Overdue To-Dos: {overdue_ids}")

    assert completion == {
        "due": 10,
        "done": 9,
        "rate_percent": 90,
        "meets_target": True,
    }

    assert overdue_ids == ["t12", "t31"]

    print("Seeded To-Do verification passed!")


if __name__ == "__main__":
    main()
