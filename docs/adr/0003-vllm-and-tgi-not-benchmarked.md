# ADR 0003: vLLM and TGI are not benchmarked

**Status**: accepted

## Context

vLLM and Hugging Face TGI are the reference serving engines for production LLM deployments. The benchmark
project compares serving engines, so leaving them out needs a reason.

## Decision

Benchmark Ollama and llama.cpp's `llama-server` only.

- **vLLM** targets NVIDIA/AMD GPUs. Its x86 CPU backend was designed around AVX-512, which 2016 consumer
  CPUs lack, and it is not optimized for GGUF-quantized inference the way llama.cpp is.
- **TGI** targets GPUs as well. Its CPU path is not meant for quantized inference on small machines.
- Both engines get their advantage from PagedAttention and continuous batching: many concurrent requests on
  a GPU. A single-user CPU benchmark would not exercise that.

## When I would choose them

| Situation | Engine |
|---|---|
| One user, laptop or edge device, CPU, GGUF | llama.cpp / Ollama |
| Shared API on GPU, tens to hundreds of concurrent users, high throughput | vLLM |
| Hugging Face-centric stack, GPU, built-in support for HF models and tooling | TGI |

All of them expose an OpenAI-compatible API, so the bench runner would only need a new entry in
`targets.yaml` and a GPU node. The rest of the stack (k8s manifests pattern, Prometheus, report) applies
as is.
