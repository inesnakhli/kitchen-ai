# Windows version of cluster-up.sh.
# Creates a single-node k3d cluster (k3s inside Docker, ~500 MB RAM) and deploys
# Ollama, llama-server, Prometheus and Grafana. Stop the recipe-chat stack first to free RAM.
#
#   .\scripts\cluster-up.ps1

. (Join-Path $PSScriptRoot "common.ps1")
Set-Location (Join-Path $PSScriptRoot "..")

$Cluster = "llm-bench"

Assert-DockerRunning
Assert-Tool "k3d" "Install it with: winget install -e --id k3d.k3d"
Assert-Tool "kubectl" "Install it with: winget install -e --id Kubernetes.kubectl"

if (Test-Native k3d cluster get $Cluster) {
    Write-Host "Cluster '$Cluster' already exists, reusing it."
} else {
    Write-Host "Creating cluster '$Cluster' (1-3 minutes)..."
    Invoke-Native k3d cluster create $Cluster --servers 1 --agents 0 "--k3s-arg=--disable=traefik@server:*" --wait
}
Invoke-Native kubectl config use-context "k3d-$Cluster"
$server = Invoke-Native kubectl config view -o "jsonpath={.clusters[?(@.name=='k3d-$Cluster')].cluster.server}"
if ("$server" -match "host\.docker\.internal:(\d+)"){
    $port = $Matches[1]
    Write-Host "Pointing kubectl to https://127.0.0.1:$port (insted of host.docker.internal)..."
    Invoke-Native kubectl config set-cluster "k3d-$Cluster" "--server=https://127.0.0.1:$port"
}
Write-Host "Checking the connection to the cluster..."
Invoke-Native kubectl cluster-info --request-timeout=20s

Write-Host "Building the benchmark image..."
Invoke-Native docker build -t llmops-bench:local .
Invoke-Native k3d image import llmops-bench:local -c $Cluster

Write-Host "Deploying Ollama, llama-server, Prometheus and Grafana..."
Invoke-Native kubectl apply -k k8s

Write-Host "Waiting for Prometheus, Grafana and Ollama..."
Invoke-Native kubectl -n llm-bench rollout status deploy/prometheus --timeout=5m
Invoke-Native kubectl -n llm-bench rollout status deploy/grafana --timeout=5m
Invoke-Native kubectl -n llm-bench rollout status deploy/ollama --timeout=30m
Write-Host "Waiting for llama-server (the first start downloads about 1 GB)..."
Invoke-Native kubectl -n llm-bench rollout status deploy/llama-server --timeout=20m

Write-Host ""
Write-Host "Cluster ready." -ForegroundColor Green
Write-Host "  Grafana:     kubectl -n llm-bench port-forward svc/grafana 3000:3000   then open http://localhost:3000"
Write-Host "  Prometheus:  kubectl -n llm-bench port-forward svc/prometheus 9090:9090"
Write-Host "  Run:         .\scripts\run-bench.ps1"
