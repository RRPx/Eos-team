# Generate a deterministic rules report from a disposable, freshly seeded database.
# Run via: scripts\test-date.bat 2026-11-18T15:00:00Z
param(
    [Parameter(Position = 0)]
    [string]$AppNow
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not $AppNow -or $AppNow -cnotmatch '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$') {
    Write-Host 'Usage: scripts\test-date.bat YYYY-MM-DDTHH:MM:SSZ' -ForegroundColor Yellow
    exit 2
}
try {
    [void][datetime]::ParseExact($AppNow, "yyyy-MM-dd'T'HH:mm:ss'Z'", [cultureinfo]::InvariantCulture)
} catch {
    Write-Error "Invalid UTC date/time: $AppNow"
    exit 2
}

$database = 'assessment_datecheck_' + [guid]::NewGuid().ToString('N').Substring(0, 16)
$stamp = $AppNow.Substring(0, 10).Replace('-', '') + '_' + $AppNow.Substring(11, 8).Replace(':', '') + 'Z'
$output = Join-Path $root "rules_report_datecheck_$stamp.json"
$dbUrl = "postgresql+psycopg://assessment:assessment@db_test:5432/$database"
$created = $false
$success = $false

function Invoke-Checked {
    param([string]$Description, [string[]]$DockerArgs)
    Write-Host "[date-test] $Description"
    & docker @DockerArgs
    if ($LASTEXITCODE -ne 0) { throw "$Description failed (exit code $LASTEXITCODE)." }
}

try {
    Invoke-Checked -Description 'Starting the backend and isolated PostgreSQL server' -DockerArgs @('compose','up','-d','db_test','backend')
    Invoke-Checked -Description 'Creating a fresh temporary database' -DockerArgs @('compose','exec','-T','db_test','psql','-v','ON_ERROR_STOP=1','-U','assessment','-d','postgres','-c',"CREATE DATABASE $database;")
    $created = $true

    Invoke-Checked -Description 'Applying database migrations' -DockerArgs @('compose','exec','-T','-e',"DATABASE_URL=$dbUrl",'backend','alembic','upgrade','head')
    Invoke-Checked -Description 'Loading the original seed data' -DockerArgs @('compose','exec','-T','-e',"DATABASE_URL=$dbUrl",'backend','python','-m','app.scripts.seed_db')
    Invoke-Checked -Description 'Backfilling seeded historical meeting summaries' -DockerArgs @('compose','exec','-T','-e',"DATABASE_URL=$dbUrl",'backend','python','-m','app.scripts.backfill_meeting_snapshots')

    Write-Host '[date-test] Generating the report'
    $jsonLines = & docker compose exec -T -e "DATABASE_URL=$dbUrl" -e "APP_NOW=$AppNow" backend python -m app.scripts.rules_report
    if ($LASTEXITCODE -ne 0) { throw 'Rules report generation failed.' }
    $json = ($jsonLines -join "`n") + "`n"
    $parsed = $json | ConvertFrom-Json
    if ($parsed.now -ne $AppNow) {
        throw "Report date mismatch: expected $AppNow, got $($parsed.now)."
    }
    [System.IO.File]::WriteAllText($output, $json, ([System.Text.UTF8Encoding]::new($false)))
    $success = $true
    Write-Host "[date-test] SUCCESS: $output" -ForegroundColor Green
    Write-Host '[date-test] The original rules_report.json and application database were not changed.'
} catch {
    Write-Host "[date-test] ERROR: $($_.Exception.Message)" -ForegroundColor Red
} finally {
    if ($created) {
        Write-Host '[date-test] Removing the temporary database'
        & docker compose exec -T db_test psql -v ON_ERROR_STOP=1 -U assessment -d postgres -c "DROP DATABASE $database;" | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[date-test] Cleanup failed; temporary database remains: $database" -ForegroundColor Yellow
            $success = $false
        }
    }
}
if (-not $success) { exit 1 }
