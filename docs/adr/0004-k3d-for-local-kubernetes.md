# ADR 0004: k3d for local Kubernetes

**Status**: accepted

## Context

The benchmark should run on real Kubernetes, the same way it would in a team cluster, but the laptop has
8 GB RAM and the models need most of it.

## Options

| Option | Idle RAM | Notes |
|---|---|---|
| minikube (VM driver) | 2 GB+ | VM overhead, slow to start |
| kind | ~1 GB | full upstream components |
| **k3d** (k3s in Docker) | ~500 MB | single binary, local-path storage and metrics-server built in |

## Decision

k3d, single server node, Traefik disabled (unused: access goes through `kubectl port-forward`).

## Consequences

- The manifests are standard (Deployments, Services, PVCs, RBAC, Job, Kustomize) and would run on any
  cluster. Only `imagePullPolicy` and the `k3d image import` step are local-specific.
- `local-path` PVCs cache downloaded models across pod restarts. `cluster-down.sh` deletes them.
- Peak usage is about 5-6 GB: k3s 0.5, Ollama up to 3, llama-server up to 2, Prometheus and Grafana 0.4.
  Other workloads must be stopped during a run.
