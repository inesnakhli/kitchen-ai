"""Settings from environment variables (see .env.example)."""

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass
class Settings:
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "postgresql://recipes:recipes@localhost:5432/recipes"))
    ollama_base_url: str = field(default_factory=lambda: _env("OLLAMA_BASE_URL", "http://localhost:11434"))
    embed_model: str = field(default_factory=lambda: _env("EMBED_MODEL", "nomic-embed-text"))
    embed_dim: int = field(default_factory=lambda: int(_env("EMBED_DIM", "768")))
    # nomic-embed-text was trained with task prefixes; set both to "" for models without them.
    embed_doc_prefix: str = field(default_factory=lambda: _env("EMBED_DOC_PREFIX", "search_document: "))
    embed_query_prefix: str = field(default_factory=lambda: _env("EMBED_QUERY_PREFIX", "search_query: "))
    gen_model: str = field(default_factory=lambda: _env("GEN_MODEL", "qwen2.5:1.5b"))
    num_ctx: int = field(default_factory=lambda: int(_env("NUM_CTX", "4096")))
    max_answer_tokens: int = field(default_factory=lambda: int(_env("MAX_ANSWER_TOKENS", "350")))
    top_k: int = field(default_factory=lambda: int(_env("TOP_K", "3")))
