#!/usr/bin/env bash
# Run the benchmark as a k8s Job, stream its logs, save the markdown report under results/.
#   ./scripts/run-bench.sh                       # full matrix (~30-45 min on a 2016 laptop)
set -euo pipefail
cd "$(dirname "$0")/.."

NS=llm-bench
STAMP=$(date +%Y%m%d-%H%M)
mkdir -p results

# Config from the repo, no rebuild needed after editing bench/*.yaml.
kubectl -n "$NS" create configmap bench-config \
  --from-file=bench/targets.yaml --from-file=bench/prompts.yaml \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl -n "$NS" delete job llm-bench --ignore-not-found --wait=true
kubectl apply -f k8s/jobs/bench-job.yaml
kubectl -n "$NS" wait --for=condition=ready pod -l job-name=llm-bench --timeout=5m

kubectl -n "$NS" logs -f job/llm-bench | tee "results/run-$STAMP.log"
sed -n '/===REPORT START===/,/===REPORT END===/p' "results/run-$STAMP.log" \
  | sed '1d;$d' > "results/report-$STAMP.md"
echo "Report: results/report-$STAMP.md"
