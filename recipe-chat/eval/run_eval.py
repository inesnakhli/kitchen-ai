"""Quality gate for the RAG chatbot, run locally and in CI on every commit.

    python eval/run_eval.py                              # retrieval + generation
    python eval/run_eval.py --retrieval-only             # seconds, no LLM
    python eval/run_eval.py --min-hit 0.8 --min-keywords 0.6 --out results.json

Metrics:
  hit@k      expected recipe is among the top-k retrieved (retrieval quality)
  cited      answer cites the expected recipe's number, e.g. [1] (grounding)
  keywords   share of expected keywords present in the answer (answer quality, crude but stable)
Exit code 1 when a metric is below its threshold, which fails the CI job.
"""

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import yaml

HERE = Path(__file__).parent


def evaluate(rag, questions: list[dict], k: int, retrieval_only: bool) -> list[dict]:
    rows = []
    for q in questions:
        t0 = time.perf_counter()
        if retrieval_only:
            sources, answer = rag.search(q["question"], k), ""
        else:
            res = rag.ask(q["question"], k)
            sources, answer = res["sources"], res["answer"]
        rank = next((s["n"] for s in sources if s["title"] == q["expected"]), None)
        row = {"question": q["question"], "expected": q["expected"], "rank": rank, "hit": rank is not None,
               "seconds": round(time.perf_counter() - t0, 2)}
        if not retrieval_only:
            low = answer.lower()
            row["cited"] = rank is not None and f"[{rank}]" in answer
            row["keywords"] = sum(kw.lower() in low for kw in q["keywords"]) / len(q["keywords"])
            row["answer"] = answer
        rows.append(row)
        print(f"  {'OK ' if row['hit'] else 'MISS'} rank={rank} {q['question']}", flush=True)
    return rows


def summarize(rows: list[dict], retrieval_only: bool) -> dict:
    summary = {"n": len(rows), "hit_at_k": round(statistics.mean(r["hit"] for r in rows), 3),
               "mean_seconds": round(statistics.mean(r["seconds"] for r in rows), 2)}
    if not retrieval_only:
        summary["cited"] = round(statistics.mean(r["cited"] for r in rows), 3)
        summary["keywords"] = round(statistics.mean(r["keywords"] for r in rows), 3)
    return summary


def main() -> None:
    from recipe_chat.config import Settings
    from recipe_chat.rag import build_rag

    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", type=Path, default=HERE / "questions.yaml")
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--retrieval-only", action="store_true")
    ap.add_argument("--min-hit", type=float, default=0.8)
    ap.add_argument("--min-keywords", type=float, default=0.6)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    settings = Settings()
    rag = build_rag(settings)
    questions = yaml.safe_load(args.questions.read_text(encoding="utf-8"))
    print(f"eval: {len(questions)} questions, gen={settings.gen_model}, embed={settings.embed_model}, "
          f"prompt={rag.prompt.version}")
    rows = evaluate(rag, questions, args.k, args.retrieval_only)
    summary = summarize(rows, args.retrieval_only)
    summary.update(gen_model=settings.gen_model, embed_model=settings.embed_model, prompt_version=rag.prompt.version)
    print(json.dumps(summary, indent=2), encoding="utf-8")
    if args.out:
        args.out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2))

    failures = []
    if summary["hit_at_k"] < args.min_hit:
        failures.append(f"hit@{args.k} {summary['hit_at_k']} < {args.min_hit}")
    if not args.retrieval_only and summary["keywords"] < args.min_keywords:
        failures.append(f"keywords {summary['keywords']} < {args.min_keywords}")
    if failures:
        sys.exit("QUALITY GATE FAILED: " + "; ".join(failures))
    print("quality gate passed")


if __name__ == "__main__":
    main()
