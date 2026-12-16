"""Versioned prompt templates stored as YAML next to this file.

Templates use `$name` placeholders (string.Template) so JSON braces need no escaping.
Bump `version` whenever a prompt changes; the version is logged with every run and eval.
"""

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

    def messages(self, **values: object) -> list[tuple[str, str]]:
        return [
            ("system", Template(self.system).substitute(values)),
            ("human", Template(self.user).substitute(values)),
        ]


@cache
def load_prompt(name: str) -> Prompt:
    data = yaml.safe_load((PROMPT_DIR / f"{name}.yaml").read_text(encoding="utf-8"))
    return Prompt(name=data["name"], version=str(data["version"]), system=data["system"], user=data["user"])
