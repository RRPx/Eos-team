
"""
Inspect the application's public REST API.

Uses OpenAPI rather than app.routes to support
FastAPI versions with nested router wrappers.

Run:
    python -m app.scripts.audit_api
"""

from collections import defaultdict

from app.main import app


def main() -> None:
    schema = app.openapi()

    routes = defaultdict(list)

    for path, operations in schema["paths"].items():
        for method, details in operations.items():
            if method.lower() not in {
                "get",
                "post",
                "put",
                "patch",
                "delete",
            }:
                continue

            tags = details.get("tags") or ["Untagged"]

            for tag in tags:
                routes[tag].append(
                    (method.upper(), path)
                )

    print("=" * 68)
    print("TEAM OS - API READINESS AUDIT")
    print("=" * 68)

    total = 0

    for tag in sorted(routes):
        print(f"\n[{tag}]")

        for method, path in sorted(routes[tag]):
            print(f"  {method:<7} {path}")
            total += 1

    print("\n" + "=" * 68)
    print(f"Total documented operations: {total}")
    print("=" * 68)

    documented_paths = set(schema["paths"])

    core_paths = {
        "Authentication": "/api/auth/me",
        "Team listing": "/api/teams",
        "Team rules": "/api/teams/{team_id}/rules",
        "Issue listing": "/api/teams/{team_id}/issues",
        "To-Do listing": "/api/teams/{team_id}/todos",
        "Score editing": (
            "/api/teams/{team_id}/measurables/"
            "{measurable_id}/scores/{week_start}"
        ),
        "Make it an Issue": (
            "/api/teams/{team_id}/measurables/"
            "{measurable_id}/scores/"
            "{week_start}/make-issue"
        ),
    }

    print("\nCORE API CHECKS")

    for label, path in core_paths.items():
        outcome = (
            "OK"
            if path in documented_paths
            else "MISSING"
        )

        print(f"  [{outcome}] {label}")

    print("\nADDITIONAL COVERAGE")

    for label, fragment in [
        ("Measurable read API", "/measurables"),
        ("Rock read API", "/rocks"),
        ("Meeting API", "/meetings"),
    ]:
        paths = [
            path
            for path in documented_paths
            if fragment in path
        ]

        print(
            f"  {label}: "
            f"{len(paths)} matching paths"
        )

    print(
        "\nNote: Matching a path does not prove "
        "the endpoint is complete or correct."
    )


if __name__ == "__main__":
    main()
