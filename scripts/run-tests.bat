@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem Run from the repository root, regardless of the caller's working directory.
pushd "%~dp0.." || (echo [run-tests] ERROR: Cannot open repository root. & exit /b 1)

set "TEST_DB_URL=postgresql+psycopg://assessment:assessment@db_test:5432/assessment_test"

echo [run-tests] Checking Docker Compose availability...
docker compose version
if errorlevel 1 goto fail

echo [run-tests] Starting application backend and dedicated test database...
docker compose up -d --wait db_test backend
if errorlevel 1 goto fail

echo [run-tests] Applying Alembic migrations to assessment_test...
docker compose exec -T -e "DATABASE_URL=%TEST_DB_URL%" backend alembic upgrade head
if errorlevel 1 goto fail

echo [run-tests] Loading original assessment seed data into assessment_test...
docker compose exec -T -e "DATABASE_URL=%TEST_DB_URL%" backend python -m app.scripts.seed_db
if errorlevel 1 goto fail

echo [run-tests] Backfilling historical meeting snapshots in assessment_test...
docker compose exec -T -e "DATABASE_URL=%TEST_DB_URL%" backend python -m app.scripts.backfill_meeting_snapshots
if errorlevel 1 goto fail

echo [run-tests] Running automated backend tests...
docker compose exec -T -e "DATABASE_URL=%TEST_DB_URL%" -e "TEST_DATABASE_URL=%TEST_DB_URL%" backend python -m pytest tests/ -q
if errorlevel 1 goto fail

echo.
echo [run-tests] SUCCESS: Backend test suite passed.
popd
exit /b 0

:fail
echo.
echo [run-tests] FAILED: See the error message above.
popd
exit /b 1
