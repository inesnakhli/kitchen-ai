"""Settings from environment variables (see .env.example)."""

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path


def load_dotenv(path: str | Path = ".env") -> None:
    """Read KEY=value lines from .env into the environment. Real environment variables win.

    Lets Windows users configure the app by editing a file in Notepad instead of typing
    shell-specific syntax. utf-8-sig: Notepad may save with a byte-order mark.
    """
    p = Path(path)
    if not p.is_file():
        return
    for raw in p.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)


def safe_console() -> None:
    """Windows consoles can lack characters the model writes (accents, emoji): replace, never crash."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")


@dataclass
class Settings:
    llm_provider: str = field(default_factory=lambda: os.environ.get("LLM_PROVIDER", "ollama"))
    llm_model: str = field(default_factory=lambda: os.environ.get("LLM_MODEL", "qwen2.5:3b"))
    ollama_base_url: str = field(default_factory=lambda: os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"))
    llm_base_url: str | None = field(default_factory=lambda: os.environ.get("LLM_BASE_URL"))
    llm_api_key: str | None = field(default_factory=lambda: os.environ.get("LLM_API_KEY"))
    num_ctx: int = field(default_factory=lambda: int(os.environ.get("LLM_NUM_CTX", "4096")))
    # json_schema = constrained decoding (Ollama). function_calling suits most hosted APIs.
    structured_method: str = field(default_factory=lambda: os.environ.get("LLM_STRUCTURED_METHOD", ""))
    pantry_db: str = field(default_factory=lambda: os.environ.get("PANTRY_DB", "pantry.db"))
    # Optional: recipe-chat MCP server (project 2), e.g. http://localhost:8001/mcp
    recipe_mcp_url: str | None = field(default_factory=lambda: os.environ.get("RECIPE_MCP_URL") or None)
    days: int = field(default_factory=lambda: int(os.environ.get("PLAN_DAYS", "5")))
    people: int = field(default_factory=lambda: int(os.environ.get("PLAN_PEOPLE", "2")))
    max_revisions: int = 3

    @property
    def method(self) -> str:
        if self.structured_method:
            return self.structured_method
        return "json_schema" if self.llm_provider == "ollama" else "function_calling"


def make_llm(s: Settings):
    if s.llm_provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=s.llm_model, base_url=s.ollama_base_url, temperature=0.2, num_ctx=s.num_ctx, keep_alive="10m"
        )
    if s.llm_provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(model=s.llm_model, base_url=s.llm_base_url, api_key=s.llm_api_key, temperature=0.2)
    raise ValueError(f"unknown LLM_PROVIDER {s.llm_provider!r} (expected 'ollama' or 'openai')")
