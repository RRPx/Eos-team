# Team OS — Assessment

A team operating-system application with a 13-week Scorecard, Issues, To-Dos, quarterly Rocks and Milestones, and collaborative Level 10 meetings. Built with **Next.js 16**, **React/TypeScript**, **FastAPI**, and **PostgreSQL**.

The application includes server-authorized meeting transitions, shared Issue focus, cross-browser updates, a persisted meeting timer, participant ratings, and historical meeting summaries.

> **Scope:** This repository is an assessment/demo implementation. Its seeded demo sign-in, local database passwords, and HTTP ports are **not** configured for public production use.

## 1. Prerequisites

- Docker Desktop with Docker Compose v2 running.
- Available local ports: `3000` (frontend), `8000` (API), `5433` (application PostgreSQL), and `5434` (test PostgreSQL).
- For local (non-Docker) development/testing: Python with a virtual environment, Node.js, and npm.

Run all Docker commands from the repository root (for example, `[E:\\somewhere\somewhere]` on Windows).

## 2. Start the application with Docker [How To Run and Test (Most Important)]

```bat
cd /d ["project_root_folder"]
docker compose up --build -d
```
Frontend and Backend links are given below, please read sequentially

To change the date and test rules report json file do this:
```bat
cd /d ["project_root_folder"]
scripts\test-date.bat 2026-11-18T15:00:00Z -> "change the date here (format must match)" and paste it in terminal, a json file will be generated in the root
```

The current Compose configuration starts:

| Service | URL or host port | Purpose |
| --- | --- | --- |
| `frontend` | http://localhost:3000 | Next.js application |
| `backend` | http://localhost:8000/docs | FastAPI / interactive API documentation |
| `db` | localhost:5433 | Application PostgreSQL (`assessment`) |
| `db_test` | localhost:5434 | Separate test PostgreSQL (`assessment_test`) |

The backend startup command waits for a healthy application database, applies Alembic migrations, runs the **idempotent** seed loader, backfills missing historical meeting snapshots, then starts Uvicorn. Backend and database health are shown by `docker compose ps`; verify the frontend in a browser as well.

### Seeded historical meeting snapshots

The backend runs `python -m app.scripts.backfill_meeting_snapshots` automatically after seeding and before starting Uvicorn. This backfill skips meetings with existing snapshots; no manual command is necessary on a fresh Docker installation.

### Useful operational commands

```bat
docker compose ps
docker compose logs --tail=100 backend
docker compose logs --tail=100 frontend
docker compose down
```

`docker compose down` stops/removes containers while preserving named volumes. **Never use `docker compose down -v` unless you intentionally want to delete both PostgreSQL volumes and their data.**

## 3. Demo identities and usage

Open http://localhost:3000. The application provides a **Demo identity** selector in the Team Page. Examples:

| User ID | Name | Role |
| --- | --- | --- |
| `u1` | Avery Admin | Administrator |
| `u2` | Blake Brooks | Team Member |
| `u3` | Casey Cho | Team Member |
| `u5` | Ellis Evans | Observer (read-only) |

Access to teams and mutations is enforced in the backend; selecting a demo identity does not bypass team permissions. In the current development configuration, demo identity switching is deliberately available; it is not production authentication.

To review collaboration:

1. Open the **Leadership** Team Page as Blake and select **Level 10 Meeting**.
2. Start or open a meeting. Use a separate browser profile for Casey, then join the same meeting.
3. The facilitator advances through **Scorecard → IDS → Conclude** and controls which Issue is being discussed.
4. During IDS, create, prioritize, solve, and link To-Dos to Issues; other authorized open browsers refresh shared data through SSE.
5. During Conclude, review To-Dos and submit eligible attendee ratings. End the meeting as facilitator to persist its snapshot.
6. Use **Meeting History** to reopen completed summaries. A meeting can also be addressed directly by its saved summary URL.

The application synchronizes **saved meeting/team state**, not live text keystrokes or cursor positions. SSE is used to notify clients to refetch authoritative API data, approximately once per second. Being able to **view** an authorized meeting is distinct from explicitly **joining** it as an attendee.

## 4. Architecture

```text
Browser (Next.js / React / TanStack Query)
   |  REST API requests, cookies, SSE notifications
   v
FastAPI (authorization, business rules, meeting lifecycle)
   |
   v
PostgreSQL (team data, meeting state, persisted snapshots)
```

- **Server-side authorization:** Team read/write access, observer restrictions, facilitator-only controls, rating eligibility, and CSRF protection on mutations.
- **Concurrency:** Database row locking and a uniqueness safeguard prevent duplicate active meetings for a team.
- **Shared meeting focus:** `current_issue_id` is stored on the meeting row. Facilitator changes are persisted and subsequently retrieved by other browsers.
- **Two clocks:** `APP_NOW` supplies deterministic assessment/business-rule dates; live meeting section timers use a real UTC anchor, survive refresh, and show overtime without automatic agenda advancement.
- **Historical integrity:** Meeting end writes a snapshot of the reviewed week, Scorecard statuses, solved Issues, created To-Dos, attendees, and rating. Later edits do not recalculate saved snapshots. New live actions use explicit meeting IDs rather than ambiguous fixed-clock timestamp ranges.

See [`DECISION_RECORD.md`](DECISION_RECORD.md) for engineering rationale, trade-offs, and limitations.

## 5. Backend tests (Windows CMD)

The automated suite uses a **separate PostgreSQL test database**, not the development database. Start the database containers if necessary:

```bat
cd /d ["project_root_folder"]
docker compose up -d db db_test
```

Then open a separate CMD session:

```bat
cd /d ["project_root_folder"]\backend
.venv\Scripts\activate
set "DATABASE_URL=postgresql+psycopg://assessment:assessment@localhost:5434/assessment_test"
alembic upgrade head
python -m pytest tests/ -q
```

If `.venv` is not present on a newly cloned checkout, create it and install the backend requirements first:

```bat
cd /d ["project_root_folder"]\backend
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

`alembic upgrade head` applies the schema, **not the seed data**. Test fixtures and assertions may require the original seed baseline; do not run seed-reset or destructive verification commands against development data. The developer reported the existing backend suite passing after bringing the test database to the current Alembic revision. A passing suite is not a claim that every newer live/history edge case has a dedicated test.

Frontend static checks (if dependencies are installed):

```bat
cd /d ["project_root_folder"]\frontend
npm ci
npx tsc --noEmit
npx eslint src
```

## 6. Rules report

The assessment requires `rules_report.json` **computed from an otherwise untouched, freshly seeded database**, using the configured assessment clock. Do **not** generate the submission report from a development database altered by manual testing.

Default business clock and calendar:

- `APP_NOW=2026-11-11T15:00:00Z`
- `COMPANY_TIMEZONE=America/Chicago`
- 13 Monday-based Scorecard weeks ending with the current week.

A dedicated report database can be initialized on the existing test PostgreSQL server. Example for an initial run (the `CREATE DATABASE` command is intended for a database that does not yet exist):

```bat
cd /d ["project_root_folder"]
docker compose exec -T db_test psql -U assessment -d postgres -c "CREATE DATABASE assessment_report;"
cd /d ["project_root_folder"]\backend
.venv\Scripts\activate
set "DATABASE_URL=postgresql+psycopg://assessment:assessment@localhost:5434/assessment_report"
set "APP_NOW=2026-11-11T15:00:00Z"
alembic upgrade head
python -m app.scripts.seed_db
python -m app.scripts.backfill_meeting_snapshots
python -m app.scripts.rules_report > ..\rules_report.json
python -m json.tool ..\rules_report.json > NUL
echo %ERRORLEVEL%
```

A final exit code of `0` from `json.tool` confirms valid JSON. Preserve the resulting **root-level `rules_report.json`** for submission. The report includes measurable statuses, weekly To-Do completion, overdue To-Dos, Rock statuses/progress, Issue ordering, and ended meeting summaries. Values are computed from the supplied `APP_NOW`, rather than hard-coded. See the original assessment starter README for the exact JSON schema and rounding rules.

**Do not rerun `CREATE DATABASE assessment_report` if it already exists.** Use a truly fresh, dedicated database when regenerating the clean-baseline report. The test database and report database must not be treated interchangeably.

### One-command date testing (Windows CMD)

You can generate a new Rules Report for **any valid UTC date** without changing the running application, editing Docker Compose, or manually creating a database:

```bat
cd /d ["project_root_folder"]
scripts\test-date.bat 2026-11-18T15:00:00Z
```

When run from a fresh clone, use the actual repository path instead of `["project_root_folder"]`. Docker Desktop must be running. The helper automatically starts the required services, creates a **temporary independent PostgreSQL database**, applies migrations, loads the original seed data, backfills historical snapshots, generates and validates the JSON, and drops only that temporary database.

It writes `rules_report_datecheck_20261118_150000Z.json` in the repository root. The original `rules_report.json` is **not overwritten**, and the live app's database and `APP_NOW` are **not modified**. Generated date-check reports are ignored by Git.

To **also test the frontend with a different application date**, edit `backend.environment.APP_NOW` in the root `docker-compose.yml`, then run:

```bat
docker compose up -d --force-recreate --no-deps backend
docker compose exec backend printenv APP_NOW
```

Refresh the browser. Remember to restore the original `APP_NOW: "2026-11-11T15:00:00Z"` and recreate the backend afterward. Changing this environment variable does **not** automatically regenerate `rules_report.json` or reset existing database records. Live meeting timers use real UTC time.

## Running Automated Tests

The project includes automated backend tests covering business rules, API endpoints, authorization, CSRF protection, meeting behavior, and concurrency scenarios.

Tests run against a **dedicated PostgreSQL test database** (`assessment_test`) to keep application data isolated.

### Run Tests with Docker (Recommended)

**1. Start the application and test database:**

```bash
docker compose up --build -d
```

**2. Apply database migrations to the test database:**

```bash
docker compose exec -e DATABASE_URL=postgresql+psycopg://assessment:assessment@db_test:5432/assessment_test backend alembic upgrade head
```

**3. Run the complete backend test suite:**

```bash
docker compose exec -e DATABASE_URL=postgresql+psycopg://assessment:assessment@db_test:5432/assessment_test -e TEST_DATABASE_URL=postgresql+psycopg://assessment:assessment@db_test:5432/assessment_test backend python -m pytest tests/ -q
```

All tests should pass when run against the properly initialized test database.

### Test Database Configuration

The test suite supports different database URLs depending on the environment:

| Environment | Database Host | Port |
|---|---|---|
| Docker | `db_test` | `5432` |
| Local development | `localhost` | `5434` |

The `TEST_DATABASE_URL` environment variable allows the tests to use the correct PostgreSQL connection without changing their code.

**Important:** Automated tests may create, update, or delete records in `assessment_test`. Never point `DATABASE_URL` or `TEST_DATABASE_URL` at the main application database.

### Test Coverage

- Scorecard and measurable business rules
- Issues, To-Dos, Rocks, and milestones
- Role-based and team-based authorization
- CSRF protection and API validation
- Meeting ratings and historical summaries
- Concurrent API requests and duplicate prevention
- Rules Report calculations and seeded data integrity

## 7. Project layout

```text
.
├── backend/                   # FastAPI, SQLAlchemy, Alembic, tests
│   ├── app/
│   ├── alembic/
│   ├── requirements.txt
│   └── alembic.ini
├── frontend/                  # Next.js / TypeScript UI
│   ├── src/
│   ├── package.json
│   └── package-lock.json
├── seed/seed.json             # Original seed IDs and source records
├── scripts/test-date.bat      # One-command date/report testing (Windows)
├── scripts/test-date.ps1      # Isolated database/report automation
├── docker-compose.yml
├── Dockerfile.backend
├── Dockerfile.frontend
├── .dockerignore
├── .gitignore
├── rules_report.json          # Clean seeded baseline report
├── DECISION_RECORD.md
└── README.md
```

The seed loader preserves the provided IDs and inserts only missing rows; it is not a destructive reset. Database volumes persist across normal container restarts.

## 8. Known limitations and submission checks

- Demo identity switching and default database credentials are for local assessment use only; never expose this Compose configuration directly to the internet.
- SSE uses periodic invalidation/refetching rather than push-per-mutation or collaborative typing.
- Test coverage of the original business-rule suite does not guarantee exhaustive coverage of newly added shared-focus and history endpoints.
- Existing historical snapshots deliberately remain immutable; older manually ended meetings from before explicit action associations are not retroactively reconstructed.
- Tests such a integration test, playwright test were overlooked as the magnitude of the whole development consumed a significant amount of time, efforts should be of 10-14h
  but it is also important to test backend and frontend logic incrementally, solving issues and building gradually took some time so some tests were left for future scopes
  intentionally.
