"""Behaviour that matters on Windows: Notepad-edited .env files, Excel-saved CSVs."""

import importlib.util
from pathlib import Path

from meal_planner.config import Settings, load_dotenv

ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("run_eval", ROOT / "eval" / "run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)


def test_load_dotenv_notepad_file(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    # Notepad: UTF-8 with BOM, CRLF line endings; quotes and comments as in .env.example
    env.write_bytes(
        "﻿LLM_MODEL=qwen2.5:1.5b\r\n# comment\r\nRECIPE_MCP_URL=\"http://localhost:8001/mcp\"\r\n"
        "PLAN_DAYS = 3\r\nLLM_PROVIDER=openai\r\n".encode()
    )
    for key in ("LLM_MODEL", "RECIPE_MCP_URL", "PLAN_DAYS"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "ollama")  # real environment variable wins over the file
    load_dotenv(env)
    s = Settings()
    assert s.llm_model == "qwen2.5:1.5b"
    assert s.recipe_mcp_url == "http://localhost:8001/mcp"
    assert s.days == 3 and s.llm_provider == "ollama"


def test_load_dotenv_missing_file_is_fine(tmp_path):
    load_dotenv(tmp_path / "nope.env")


def test_baseline_saved_by_french_excel(tmp_path):
    csv_path = tmp_path / "manual_baseline.csv"
    csv_path.write_bytes("﻿scenario;manual_minutes;manual_urgent_used\r\ns01;12,5;2\r\ns02;;\r\n".encode())
    rows = run_eval.load_baseline(csv_path)
    assert list(rows) == ["s01"]
    assert rows["s01"]["manual_minutes"] == "12.5" and rows["s01"]["manual_urgent_used"] == "2"


def test_baseline_empty_file(tmp_path):
    (tmp_path / "b.csv").write_text("", encoding="utf-8")
    assert run_eval.load_baseline(tmp_path / "b.csv") == {}
