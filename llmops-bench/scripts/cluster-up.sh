#!/usr/bin/env bash
# Create a single-node k3d cluster (k3s in Docker, ~500 MB RAM) and deploy Ollama, llama-server,
# Prometheus and Grafana. Stop the recipe-chat compose stack first to free RAM.
set -euo pipefail
cd "$(dirname "$0")/.."

CLUSTER=llm-bench
if ! k3d cluster list "$CLUSTER" >/dev/null 2>&1; then
  k3d cluster create "$CLUSTER" --servers 1 --agents 0 \
    --k3s-arg "--disable=traefik@server:*" --wait
fi
kubectl config use-context "k3d-$CLUSTER" >/dev/null

docker build -t llmops-bench:local .
k3d image import llmops-bench:local -c "$CLUSTER"

kubectl apply -k k8s
echo "Waiting for Prometheus, Grafana and Ollama..."
kubectl -n llm-bench rollout status deploy/prometheus --timeout=5m
kubectl -n llm-bench rollout status deploy/grafana --timeout=5m
kubectl -n llm-bench rollout status deploy/ollama --timeout=10m
echo "Waiting for llama-server (first start downloads ~1 GB)..."
kubectl -n llm-bench rollout status deploy/llama-server --timeout=20m

cat <<EOF

Cluster ready.
  Grafana:     kubectl -n llm-bench port-forward svc/grafana 3000:3000      -> http://localhost:3000
  Prometheus:  kubectl -n llm-bench port-forward svc/prometheus 9090:9090
  Run:         ./scripts/run-bench.sh
EOF
