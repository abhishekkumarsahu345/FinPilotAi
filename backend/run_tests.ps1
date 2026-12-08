# FinPilot AI Test Runner
# Compatible with Python 3.13 on Windows
#
# This script runs the full test suite with the proper configuration
# to avoid pytest capture bugs on Python 3.13 + Windows.
#
# Usage:
#   .\run_tests.ps1                    # Run all tests
#   .\run_tests.ps1 -Verbose          # Run with verbose output
#   .\run_tests.ps1 -Coverage         # Run with coverage report

param(
    [switch]$Verbose,
    [switch]$Coverage
)

Write-Host "=====================================" -ForegroundColor Cyan
Write-Host "FinPilot AI Test Suite" -ForegroundColor Cyan
Write-Host "=====================================" -ForegroundColor Cyan
Write-Host ""

# Check if virtual environment is activated
if (-not $env:VIRTUAL_ENV) {
    Write-Host "[!] Virtual environment not activated. Activating..." -ForegroundColor Yellow
    .\.venv\Scripts\Activate.ps1
}

# Check Docker services
Write-Host "Checking Docker services..." -ForegroundColor Gray
$dockerStatus = docker compose ps --format json 2>$null | ConvertFrom-Json
$postgresRunning = $false
$redisRunning = $false

foreach ($service in $dockerStatus) {
    if ($service.Service -eq "postgres" -and $service.State -eq "running") {
        $postgresRunning = $true
    }
    if ($service.Service -eq "redis" -and $service.State -eq "running") {
        $redisRunning = $true
    }
}

if (-not $postgresRunning -or -not $redisRunning) {
    Write-Host "[!] Docker services not running. Starting..." -ForegroundColor Yellow
    docker compose up -d
    Start-Sleep -Seconds 3
}

Write-Host "[OK] Environment ready" -ForegroundColor Green
Write-Host ""

# Build pytest command
$pytestArgs = @(
    "--ignore=test_query_data_stage2.py",
    "--ignore=test_simple.py"
)

if ($Verbose) {
    $pytestArgs += "-v"
}

if ($Coverage) {
    $pytestArgs += @(
        "--cov=.",
        "--cov-report=html",
        "--cov-report=term"
    )
}

Write-Host "Running tests..." -ForegroundColor Cyan
Write-Host "Command: python -m pytest $($pytestArgs -join ' ')" -ForegroundColor Gray
Write-Host ""

# Run pytest
python -m pytest @pytestArgs

$exitCode = $LASTEXITCODE

Write-Host ""
if ($exitCode -eq 0) {
    Write-Host "=====================================" -ForegroundColor Green
    Write-Host "[PASS] All tests passed!" -ForegroundColor Green
    Write-Host "=====================================" -ForegroundColor Green
} else {
    Write-Host "=====================================" -ForegroundColor Red
    Write-Host "[FAIL] Some tests failed" -ForegroundColor Red
    Write-Host "=====================================" -ForegroundColor Red
}

if ($Coverage) {
    Write-Host ""
    Write-Host "[INFO] Coverage report generated: htmlcov/index.html" -ForegroundColor Cyan
}

exit $exitCode
