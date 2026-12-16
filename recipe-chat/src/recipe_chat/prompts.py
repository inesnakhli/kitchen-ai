"""Versioned prompt templates (YAML, `$name` placeholders). Bump `version` on every change."""

from dataclasses import dataclass
from functools import cache
from pathlib import Path
from string import Template

import yaml

PROMPT_DIR = Path(__file__).parent / "prompts"


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str
    system: str
    user: str

    def messages(self, **values: object) -> list[dict]:
        return [
            {"role": "system", "content": Template(self.system).substitute(values)},
            {"role": "user", "content": Template(self.user).substitute(values)},
        ]


@cache
def load_prompt(name: str) -> Prompt:
    data = yaml.safe_load((PROMPT_DIR / f"{name}.yaml").read_text(encoding="utf-8"))
    return Prompt(name=data["name"], version=str(data["version"]), system=data["system"], user=data["user"])
