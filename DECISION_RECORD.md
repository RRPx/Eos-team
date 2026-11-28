# Engineering Decision Record

**Project:** Senior AI-First Software Engineer Assessment — Team OS / Level 10 Meetings  
**Status:** Most of the core features are working including level 10 meeting
**Assessment business clock:** `2026-11-11T15:00:00Z` (`APP_NOW`)  
**Company time zone:** `America/Chicago`

## 1. Architecture and division of responsibility

The solution is a Next.js/React/TypeScript frontend backed by a FastAPI application and PostgreSQL. The frontend uses TanStack Query for server data and cache invalidation. FastAPI owns business rules, authentication/authorization checks, and meeting transitions; PostgreSQL owns persisted domain records, constraints, and historical snapshots. The application is started with Docker Compose (PostgreSQL, FastAPI, Next.js; a separate PostgreSQL service is available for tests).

**Why:** Separate API/business logic from presentation, reuse business-rule functions across API and rules report, and keep state durable across browser refreshes and server restarts. The frontend may hide unauthorized controls for usability, but the API remains the authority.

## 2. Team access and meeting control

Requests to team resources pass through server-side team access dependencies. Readable and writable team permissions are distinct. Meeting actions are further restricted: only the facilitator can advance sections, end the meeting, and change the shared Issue under discussion; ratings are validated server-side against the meeting section and attendance/role requirements. Mutating routes use CSRF checks. The user interface reflects permissions but does not substitute for them.

**Trade-off:** Demo identities and local-development credentials make assessment verification convenient. These are not a production authentication or secret-management solution.

## 3. Real-time collaboration and shared focus

The frontend establishes an authenticated Server-Sent Events connection for an authorized team. The backend emits a `connected` event and periodic `invalidate` signals (approximately once per second). On each signal, the frontend invalidates the active-meeting and relevant Scorecard/Issues/To-Dos/context queries and refetches authoritative state. The meeting row stores the facilitator-controlled `current_issue_id`; attendees therefore see the same selected Issue, including after reconnect or refresh. Server-owned meeting state also includes the agenda section, attendance, and persisted timer anchor.

**Why SSE:** One-way server-to-browser notifications are sufficient because all mutations use ordinary authenticated REST requests. Periodic invalidation avoids relying on an in-process event bus, including when application workers differ.

**Trade-off:** This is near-real-time synchronization, not collaborative text editing or cursor presence. Poll-like invalidation produces repeated read requests even when nothing changed; a production-scale version could publish change-triggered events through a message broker. An open SSE stream is not proof that someone explicitly joined a meeting: attendance is separately recorded.

## 4. Meeting lifecycle, concurrency and timers

A meeting progresses through **Scorecard → IDS → Conclude**. A team may have only one active meeting. The API serializes start operations with a row lock and uses a database uniqueness safeguard to reject concurrent duplicate starts. Meeting mutation endpoints validate the current meeting/section and actor on the server. The application does not automatically advance a section when its timer expires.

**Two clocks serve different purposes:** `APP_NOW` supplies deterministic assessment/business-rule timestamps and Chicago-local calendar decisions. The live section timer instead uses a persisted real UTC start anchor, with elapsed/remaining time derived from that anchor and returned by the API. This allows the clock to survive page refreshes and maintain approximate alignment across participants.

**Trade-off:** Clients may show small clock discrepancies due to network delay and display cadence; the database and API remain authoritative for lifecycle state.

## 5. Business rules and report reproducibility

The business-rule layer computes 13 Monday-based Scorecard weeks, measurable statuses, weekly To-Do completion, overdue To-Dos, Rocks/milestones, and Issue ordering. Date-only deadlines are interpreted in `America/Chicago`. Percentages and meeting ratings follow the assessment's specified half-up rounding rules. The `rules_report` command derives the required JSON from database contents under `APP_NOW`, rather than hard-coding the expected output.

A dedicated freshly seeded report database is used to produce `rules_report.json`; it is intentionally separate from the mutable development and test databases. The seed loader retains original IDs and is designed to be idempotent. Historical source meetings (`mt1`, `mt2`) remain included.

## 6. Meeting action tracking and immutable summaries

The assessment clock is fixed, so timestamp-range comparisons alone cannot reliably determine which *live* meeting solved an Issue or created a To-Do. Consequently, live Issue resolutions and new To-Dos carry explicit meeting associations (`solved_in_meeting_id`, `created_in_meeting_id`). At meeting completion, the backend persists a `MeetingSnapshot` containing the reviewed Scorecard week and statuses, solved Issue IDs, created To-Do IDs, attendee IDs, and aggregate rating. Completed summaries are served from their persisted snapshot rather than recalculated from later mutable records. Seeded historical meetings retain compatible historical reconstruction/backfill behavior.

**Trade-off:** Older test meetings completed before action association was implemented cannot be reliably reconstructed from the fixed timestamps. The implementation does not retroactively rewrite those saved snapshots.

## 7. Data integrity and testing

PostgreSQL foreign keys, checks, uniqueness rules, and transaction/locking logic supplement API validation. In addition to the manual two-browser verification of shared agenda/Issue selection and SSE refresh, the backend's existing automated test suite was run by the developer and reported passing after the dedicated test database was brought to the current Alembic head. This confirms the existing suite, but **does not by itself prove that every later-added live meeting/history edge case has dedicated automated coverage**.

The development database, test database, and freshly seeded report database are intentionally distinct. Database migrations are applied before seed loading; test data must not be used to generate the clean-baseline rules report.

## 8. Deployment and operational limitations

Docker Compose builds and starts PostgreSQL, FastAPI, and Next.js; the backend container applies Alembic migrations, runs the idempotent seed loader, and then starts Uvicorn. The frontend reaches the backend through Docker networking. In the developer's latest local check, the backend and database containers reported healthy and the frontend was running.

The Compose setup is intended for local assessment review, **not internet-facing production deployment**. Its default database credentials, demo session configuration, published local ports, lack of TLS/reverse proxy, and absence of production observability/backup procedures must be addressed before public hosting.

## 9. What would improve with more time

1. Publish domain-change events rather than invalidating queries every second, with an inter-worker message broker and measured synchronization latency.
2. Add dedicated integration tests for facilitator-controlled shared Issue selection, history authorization, reconnection, and concurrent meeting actions.
3. Implement production identity management, secret rotation, TLS, rate limits, structured logs, metrics, backups, and deployment health monitoring.
4. Improve presence/participation indicators separately from team-level viewing permissions; optional active-speaker/cursor collaboration is outside the current scope.

## 10. Verification references

- Run application: `docker compose up --build -d` (repository root).
- Backend tests: `python -m pytest tests/ -q` (backend virtual environment; migrated test database).
- Rules report: `python -m app.scripts.rules_report` with `DATABASE_URL` pointing to a freshly seeded database and `APP_NOW` specified.
- Browser: `http://localhost:3000`; backend API documentation: `http://localhost:8000/docs`.

## 11. Future Improvements
Extend the existing Make it an Issue workflow to off-track Rocks and overdue To-Dos, using source-based uniqueness constraints to prevent duplicate open Issues. 
Introduce optimistic concurrency control with version columns for Scorecard and Issue priority updates, rejecting stale writes with HTTP 409.
Add a persistent audit-event table recording actor, entity, action, timestamp, and changes. 
For 1,000-company scale, enforce tenant-scoped queries and indexes, use pagination, monitor query performance, and scale application instances horizontally.

**Boundary:** This document records design decisions and observed checks; it is not a claim that external production deployment, load testing, or all possible edge cases have been verified.
