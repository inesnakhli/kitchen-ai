#!/usr/bin/env bash
# Delete the cluster and everything in it (downloaded models included).
set -euo pipefail
k3d cluster delete llm-bench
