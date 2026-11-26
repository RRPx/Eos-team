
import json
import sys

from app.db.session import SessionLocal
from app.rules.clock import app_now
from app.services.rules_report import generate_rules_report


def main():
    now = app_now()

    with SessionLocal() as db:
        report = generate_rules_report(
            db=db,
            now=now,
        )

    json.dump(
        report,
        sys.stdout,
        indent=2,
        ensure_ascii=True,
        allow_nan=False,
    )

    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
