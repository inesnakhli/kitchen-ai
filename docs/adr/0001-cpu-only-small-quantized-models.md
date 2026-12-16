# ADR 0001: CPU only, small quantized models

**Status**: accepted

## Context

The target machine is a 2016 laptop: 2 cores / 4 threads, AVX2, no AVX-512, 8 GB RAM, no usable GPU.
Every workflow must finish in minutes to a few hours.

## Decision

- Run every model locally through llama.cpp-based engines (Ollama, llama-server) in GGUF format.
- Default to Q4_K_M quantization. Model sizes per job:
  - meal-planner agent: **qwen2.5:3b**. Planning across several constraints (expiry, variety, candidates) is
    the hardest task here. Constrained decoding guarantees valid JSON, not a sensible plan, so the agent
    gets the largest model that fits. Run the eval with `LLM_MODEL=qwen2.5:1.5b` to check whether 1.5B is enough.
  - recipe-chat answers: **qwen2.5:1.5b**. The answer is grounded in retrieved recipes, so a smaller model is enough.
  - embeddings: **nomic-embed-text** (137M parameters).
  - CI quality gate: **qwen2.5:0.5b**, to keep the job short on GitHub's runner.
- One request at a time (`OLLAMA_NUM_PARALLEL=1`); the CPU is the bottleneck anyway.
- Optional hosted OpenAI-compatible API for the agent during development only. Final measurements are local.

## Consequences

- Expected decode speed on this CPU is roughly 3-6 tok/s for 3B and 10-20 tok/s for 1-1.5B (llmops-bench
  measures the real numbers), so prompts and outputs
  stay short (`num_predict` caps, at most 8 ingredients per meal, top-3 retrieval).
- Quality is lower than with 7-8B models. The design compensates by giving the LLM narrow tasks and doing
  everything deterministic in code (see ADR 0002).
- Everything runs offline and costs nothing per request. Recipes and pantry data never leave the machine.
