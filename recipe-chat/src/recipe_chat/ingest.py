"""Load recipes, embed them, store them in pgvector.

    python -m recipe_chat.ingest --markdown data/sample
    python -m recipe_chat.ingest --recipenlg full_dataset.csv --limit 2000

RecipeNLG has ~2.2M recipes: embedding all of them on a 2016 CPU would take days.
A seeded random sample of 500-2000 gives a realistic collection that indexes in minutes.
"""

import argparse
import csv
import json
import random
import re
import sys
import time
from collections.abc import Iterator
from pathlib import Path

from .models import Recipe


def parse_markdown(text: str, source: str = "") -> list[Recipe]:
    """One or more recipes per file:  '# Title' / '## Ingredients' bullets / '## Steps' lines."""
    recipes: list[Recipe] = []
    for chunk in re.split(r"(?m)^# ", text):
        if not chunk.strip():
            continue
        lines = chunk.strip().splitlines()
        title, section = lines[0].strip(), None
        ingredients: list[str] = []
        steps: list[str] = []
        for line in lines[1:]:
            stripped = line.strip()
            if stripped.lower().startswith("## ingredient"):
                section = "ing"
            elif stripped.lower().startswith(("## step", "## method", "## direction")):
                section = "steps"
            elif stripped and section == "ing":
                ingredients.append(re.sub(r"^[-*]\s*", "", stripped))
            elif stripped and section == "steps":
                steps.append(re.sub(r"^(\d+[.)]|[-*])\s*", "", stripped))
        if title and ingredients:
            recipes.append(Recipe(title=title, ingredients=ingredients, directions=steps, source=source))
    return recipes


def load_markdown_dir(path: Path) -> list[Recipe]:
    files = [path] if path.is_file() else sorted(path.glob("**/*.md"))
    return [r for f in files for r in parse_markdown(f.read_text(encoding="utf-8"), source=f.name)]


def _iter_recipenlg(path: Path) -> Iterator[Recipe]:
    csv.field_size_limit(sys.maxsize)
    with path.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                yield Recipe(
                    title=row["title"].strip(),
                    ingredients=json.loads(row["ingredients"]),
                    directions=json.loads(row["directions"]),
                    source=row.get("link") or row.get("source") or "RecipeNLG",
                )
            except (KeyError, json.JSONDecodeError):
                continue


def sample_recipenlg(path: Path, limit: int, seed: int = 42) -> list[Recipe]:
    """Reservoir sampling: one streaming pass over the 2 GB file, constant memory."""
    rng = random.Random(seed)
    reservoir: list[Recipe] = []
    for i, recipe in enumerate(_iter_recipenlg(path)):
        if i < limit:
            reservoir.append(recipe)
        else:
            j = rng.randint(0, i)
            if j < limit:
                reservoir[j] = recipe
    return reservoir


def ingest(recipes: list[Recipe], store, embedder, batch_size: int = 32) -> int:
    store.init()
    total, start = 0, time.perf_counter()
    for i in range(0, len(recipes), batch_size):
        batch = recipes[i : i + batch_size]
        total += store.upsert(batch, embedder.embed_documents([r.embedding_text() for r in batch]))
        rate = total / (time.perf_counter() - start)
        print(f"\r{total}/{len(recipes)} recipes ({rate:.1f}/s)", end="", flush=True)
    print()
    return total


def main(argv: list[str] | None = None) -> None:
    from .config import Settings
    from .embeddings import OllamaEmbedder
    from .store import PgVectorStore

    ap = argparse.ArgumentParser(prog="recipe-ingest")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--markdown", type=Path, help="file or directory of .md recipes")
    src.add_argument("--recipenlg", type=Path, help="RecipeNLG full_dataset.csv")
    ap.add_argument("--limit", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args(argv)

    if args.markdown:
        recipes = load_markdown_dir(args.markdown)
    else:
        recipes = sample_recipenlg(args.recipenlg, args.limit, args.seed)
    print(f"loaded {len(recipes)} recipes")
    s = Settings()
    store = PgVectorStore(s.database_url, s.embed_dim)
    embedder = OllamaEmbedder(s.ollama_base_url, s.embed_model, s.embed_doc_prefix, s.embed_query_prefix)
    n = ingest(recipes, store, embedder)
    print(f"done: {n} upserted, {store.count()} recipes in the index")


if __name__ == "__main__":
    main()
