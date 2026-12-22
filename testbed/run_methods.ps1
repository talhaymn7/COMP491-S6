# Run selected methods on selected testbeds, then rebuild each summary.md.
# Usage (PowerShell, Docker Desktop running), from testbed/:
#   .\run_methods.ps1 -Suites base,ext -Methods P1,P2
#   .\run_methods.ps1 -Suites holdout -Methods truth,A,B,Bdtm,R,P1,P2
# Methods: truth, A, B, Bdtm (django-test-migrations + witness sanity check), R, P1, P2.
# P1 and P2 also run their ablation without code tracking (P_TRACK_CODE=0).
param(
    [string[]]$Suites = @("base", "ext"),
    [string[]]$Methods = @("P1", "P2")
)
# Docker writes progress to stderr; with Windows PowerShell 5.1 that must not count as an error.
$ErrorActionPreference = "Continue"
docker compose up -d db 2>&1 | Out-Host
docker compose build runner 2>&1 | Out-Host
if ($LASTEXITCODE -ne 0) { throw "docker compose build failed" }
# Wait until PostgreSQL accepts connections (it may be in crash recovery after a Docker restart).
for ($i = 0; $i -lt 60; $i++) {
    docker compose exec -T db pg_isready -U rbtest -d rbtest 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep -Seconds 5
}
if ($LASTEXITCODE -ne 0) { throw "database not ready" }

function Run([string]$suite, [string]$script, [string[]]$envs = @()) {
    $args_ = @("compose", "run", "--rm", "-T", "-w", "/work/harness", "-e", "RB_SUITE=$suite")
    foreach ($e in $envs) { $args_ += @("-e", $e) }
    $args_ += @("runner", $script)
    Write-Host "== $suite : $script $($envs -join ' ')"
    & docker @args_ 2>&1 | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "$script failed on $suite" }
}

foreach ($suite in $Suites) {
    foreach ($m in $Methods) {
        switch ($m) {
            "truth" { Run $suite "validate_truth.py" }
            "A"     { Run $suite "run_static.py" }
            "B"     { Run $suite "run_fixed.py" }
            "Bdtm"  { Run $suite "run_dtm.py"; Run $suite "run_dtm.py" @("DTM_WITNESS=1") }
            "R"     { Run $suite "run_random.py" }
            "P1"    { Run $suite "run_change_aware.py" @("P_VERSION=1"); Run $suite "run_change_aware.py" @("P_VERSION=1", "P_TRACK_CODE=0") }
            "P2"    { Run $suite "run_change_aware.py" @("P_VERSION=2"); Run $suite "run_change_aware.py" @("P_VERSION=2", "P_TRACK_CODE=0") }
            default { throw "unknown method $m" }
        }
    }
    Run $suite "report.py"
}
Write-Host "Done."
