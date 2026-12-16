# Windows version of run-bench.sh.
# Runs the benchmark as a Kubernetes Job, shows its progress, saves the report under results\.
# Full matrix: about 30-45 minutes on a 2016 laptop.
#
#   .\scripts\run-bench.ps1

. (Join-Path $PSScriptRoot "common.ps1")
Set-Location (Join-Path $PSScriptRoot "..")

$Ns = "llm-bench"
$Stamp = Get-Date -Format "yyyyMMdd-HHmm"
New-Item -ItemType Directory -Force -Path "results" | Out-Null
$Log = Join-Path "results" "run-$Stamp.log"
$Report = Join-Path "results" "report-$Stamp.md"

Assert-DockerRunning
Assert-Tool "kubectl" "Install it with: winget install -e --id Kubernetes.kubectl"

# Targets and prompts come from the repo: edit bench\*.yaml and re-run, no rebuild needed.
Write-Host "Uploading the benchmark settings..."
Invoke-Native kubectl -n $Ns delete configmap bench-config --ignore-not-found
Invoke-Native kubectl -n $Ns create configmap bench-config "--from-file=bench/targets.yaml" "--from-file=bench/prompts.yaml"

Write-Host "Starting the benchmark..."
Invoke-Native kubectl -n $Ns delete job llm-bench --ignore-not-found --wait=true
Invoke-Native kubectl apply -f k8s/jobs/bench-job.yaml

$deadline = (Get-Date).AddMinutes(2)
$ErrorActionPreference = "Continue"
while (-not (kubectl -n $Ns get pods -l job-name=llm-bench -o name 2>$null)){
    if ((Get-Date) -gt $deadline) { throw "The benchmark pod was not created. Run: kubectl -n $Ns describe job llm-bench"}
    Start-Sleep -Seconds 2
}
$ErrorActionPreference = "Stop"
Invoke-Native kubectl -n $Ns wait --for=condition=ready pod -l job-name=llm-bench --timeout=10m

Write-Host "Running. Progress below (you can also watch Grafana)." -ForegroundColor Green
kubectl -n $Ns logs -f job/llm-bench | Tee-Object -FilePath $Log

# Keep only the markdown report printed between the two markers.
$lines = @(Get-Content $Log)
$start = [array]::IndexOf($lines, "===REPORT START===")
$end = [array]::IndexOf($lines, "===REPORT END===")
if ($start -ge 0 -and $end -gt $start + 1) {
    $lines[($start + 1)..($end - 1)] | Set-Content -Path $Report -Encoding UTF8
    Write-Host ""
    Write-Host "Report saved: $Report" -ForegroundColor Green
    Write-Host "Open the folder with:  explorer results"
} else {
    Write-Host "No report found in the log. See $Log for what happened." -ForegroundColor Yellow
    exit 1
}
