# Windows version of cluster-down.sh.
# Deletes the benchmark cluster and everything in it, including the downloaded models (~8 GB).
# They will be downloaded again by the next cluster-up.
#
#   .\scripts\cluster-down.ps1          asks for confirmation
#   .\scripts\cluster-down.ps1 -Yes     no question

param([switch]$Yes)

. (Join-Path $PSScriptRoot "common.ps1")

if (-not $Yes) {
    $answer = Read-Host "Delete the 'llm-bench' cluster and its downloaded models? Type y to confirm"
    if ($answer -notin @("y", "Y", "yes")) {
        Write-Host "Nothing deleted."
        exit 0
    }
}
Assert-DockerRunning
Invoke-Native k3d cluster delete llm-bench
Write-Host "Cluster deleted." -ForegroundColor Green
