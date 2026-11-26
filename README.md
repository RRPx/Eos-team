## Rules Report and Testing

The application uses PostgreSQL and a fixed, configurable application clock. The default `APP_NOW` is `2026-11-11T15:00:00Z`, and business weeks and calendar dates use `America/Chicago`.

### Reproduce the Rules Report from a fresh database

From the `backend` directory, with Python dependencies installed:

```bash
docker compose -f ../docker-compose.yml up -d db_test
python -m app.scripts.verify_rules_report
```

The verification command resets only the isolated `assessment_test` database, applies Alembic migrations, loads the original `seed.json`, builds the seeded historical meeting snapshots, verifies the report at multiple application clocks, and runs the Pytest suite.

It then saves the validated default-clock report as `rules_report.json` in the repository root.

**Warning:** This verification command discards existing data in the dedicated test database. It does not reset the development database.

### Generate the report from an already initialized database

```bash
python -m app.scripts.rules_report
```

The command prints JSON to standard output using the configured `DATABASE_URL` and `APP_NOW`.

To save the output from the backend directory:

```bash
python -m app.scripts.rules_report > ../rules_report.json
```

### Run tests

```bash
python -m pytest tests/ -v
```

The current tests cover business-rule boundaries, timezone handling, seeded database calculations, report structure, alternative clocks, and historical meeting summaries.

### Clock and historical-summary strategy

Application calculations use an explicit, timezone-aware clock derived from `APP_NOW`, rather than the machine's current date.

The Team Page and Rules Report share the same business-rule functions.

Completed meeting summaries are stored as immutable PostgreSQL JSON snapshots. The two seeded meetings are reconstructed from the supplied historical records during initialization. The seed does not contain a complete event-by-event edit history; reconstructed meeting summaries therefore reflect the available seeded data.

This setup is intended for local assessment development. Authentication, API authorization tests, real-time meeting tests, and the final Docker application startup are implemented in subsequent stages.