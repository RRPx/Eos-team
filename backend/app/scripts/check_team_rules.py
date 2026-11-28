
from app.db.session import SessionLocal
from app.rules.clock import app_now
from app.services.team_rules import calculate_team_rules


def main():
    now = app_now()

    with SessionLocal() as db:
        leadership = calculate_team_rules(
            db, "team_lead", now
        )

        sales = calculate_team_rules(
            db, "team_sales", now
        )

        operations = calculate_team_rules(
            db, "team_ops", now
        )

    # Leadership: verify the last closed week.
    assert leadership["measurable_status"]["m1"][
        "2026-11-02"
    ] == "off_track"

    assert leadership["measurable_status"]["m2"][
        "2026-11-02"
    ] == "on_track"

    assert leadership["measurable_status"]["m1"][
        "2026-11-09"
    ] == "pending"

    assert leadership["todo_completion"][
        "2026-11-02"
    ] == {
        "due": 10,
        "done": 9,
        "rate_percent": 90,
        "meets_target": True,
    }

    assert leadership["overdue_todos"] == [
        "t12",
        "t31",
    ]

    assert leadership["rocks"]["r1"] == {
        "status": "on_track",
        "progress_percent": 33,
    }

    assert leadership["rocks"]["r2"] == {
        "status": "off_track",
        "progress_percent": 13,
    }

    assert leadership["issue_order"] == [
        "i2", "i1", "i5", "i3", "i4"
    ]

    # Verify all three teams are represented.
    assert set(leadership["measurable_status"]) == {
        "m1", "m2", "m3", "m4", "m5"
    }

    assert set(sales["measurable_status"]) == {"m6"}
    assert set(operations["measurable_status"]) == {"m7"}

    assert sales["issue_order"] == ["i8"]
    assert operations["issue_order"] == ["i9"]

    # Every Measurable and completion series has 13 weeks.
    for team_result in [leadership, sales, operations]:
        assert len(team_result["todo_completion"]) == 13

        for statuses in team_result[
            "measurable_status"
        ].values():
            assert len(statuses) == 13

    print("Leadership:")
    print("  Completion:",
          leadership["todo_completion"]["2026-11-02"])
    print("  Overdue:", leadership["overdue_todos"])
    print("  Rocks:", leadership["rocks"])
    print("  Issue order:", leadership["issue_order"])

    print("\nSales:")
    print("  Issue order:", sales["issue_order"])

    print("\nOperations:")
    print("  Issue order:", operations["issue_order"])

    print("\nAll Step 4D database checks passed!")


if __name__ == "__main__":
    main()
