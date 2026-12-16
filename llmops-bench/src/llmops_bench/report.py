"""Markdown report from target summaries."""

import datetime as dt


def _fmt(v, suffix: str = "") -> str:
    return "-" if v is None else f"{v:g}{suffix}"


def render(summaries: list[dict], meta: dict) -> str:
    rows = sorted(summaries, key=lambda s: (-(s["quality"] or 0), -(s["tokens_per_s"] or 0)))
    lines = [
        f"# LLM bench, {meta.get('date', dt.date.today().isoformat())}",
        "",
        f"{meta.get('cases', '?')} prompts x {meta.get('repeats', 1)} repeat(s), max_tokens={meta.get('max_tokens')}, "
        f"temperature={meta.get('temperature')}. Host: {meta.get('host', 'unknown')}.",
        "",
        "| target | engine | quant | quality | tok/s | TTFT p50 | total p50 | cold start | memory | errors |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in rows:
        lines.append(
            f"| {s['name']} | {s['engine']} | {s['quant']} | {_fmt(s['quality'])} | {_fmt(s['tokens_per_s'])} "
            f"| {_fmt(s['ttft_p50'], ' s')} | {_fmt(s['total_p50'], ' s')} | {_fmt(s['load_s'], ' s')} "
            f"| {_fmt(s['memory_mb'], ' MB')} | {s['errors']}/{s['n']} |"
        )
    valid = [s for s in rows if s["quality"] is not None and s["tokens_per_s"]]
    if valid:
        fastest = max(valid, key=lambda s: s["tokens_per_s"])
        best = max(valid, key=lambda s: (s["quality"], s["tokens_per_s"]))
        # Trade-off: best quality among targets at least half as fast as the fastest one.
        usable = [s for s in valid if s["tokens_per_s"] >= fastest["tokens_per_s"] / 2]
        pick = max(usable, key=lambda s: (s["quality"], s["tokens_per_s"]))
        lines += [
            "",
            f"- **Fastest**: {fastest['name']} ({fastest['tokens_per_s']:g} tok/s)",
            f"- **Best quality**: {best['name']} ({best['quality']:g})",
            f"- **Trade-off pick** (best quality at >= 50% of top speed): {pick['name']}",
        ]
    pairs = _quant_pairs(valid)
    if pairs:
        lines += ["", "Quantization effect (Q8_0 vs Q4_K_M, same model and engine):", ""]
        for fam, q4, q8 in pairs:
            lines.append(
                f"- {fam}: Q8 is {q8['tokens_per_s'] / q4['tokens_per_s']:.2f}x the speed of Q4, "
                f"quality {q4['quality']:g} -> {q8['quality']:g}"
            )
    return "\n".join(lines) + "\n"


def _quant_pairs(rows: list[dict]) -> list[tuple[str, dict, dict]]:
    out = []
    for fam in sorted({s["family"] for s in rows if s["family"]}):
        for engine in sorted({s["engine"] for s in rows}):
            by_q = {s["quant"]: s for s in rows if s["family"] == fam and s["engine"] == engine}
            if "Q4_K_M" in by_q and "Q8_0" in by_q:
                out.append((f"{fam} ({engine})", by_q["Q4_K_M"], by_q["Q8_0"]))
    return out
