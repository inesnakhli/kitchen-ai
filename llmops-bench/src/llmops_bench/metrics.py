"""Prometheus metrics exposed by the bench runner while it runs (scraped via pod annotations)."""

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

LABELS = ["target", "engine", "quant", "family"]


class BenchMetrics:
    def __init__(self, registry: CollectorRegistry | None = None) -> None:
        self.registry = registry or CollectorRegistry()
        r = self.registry
        self.requests = Counter("bench_requests", "Benchmark requests", ["target", "status"], registry=r)
        self.request_seconds = Histogram(
            "bench_request_seconds", "Full request duration", ["target"], registry=r,
            buckets=(1, 2, 5, 10, 20, 30, 45, 60, 90, 120, 180, 300),
        )
        self.tokens_per_second = Gauge("bench_tokens_per_second", "Median decode speed", LABELS, registry=r)
        self.ttft_seconds = Gauge("bench_ttft_seconds", "Median time to first token", LABELS, registry=r)
        self.quality = Gauge("bench_quality_score", "Mean keyword score (0-1)", LABELS, registry=r)
        self.memory_mb = Gauge("bench_memory_mb", "Peak memory during the target's run", LABELS, registry=r)
        self.load_seconds = Gauge("bench_load_seconds", "Cold start (first request incl. model load)", LABELS,
                                  registry=r)
        self.progress = Gauge("bench_progress_ratio", "Share of targets done", registry=r)

    def observe_request(self, target: str, ok: bool, total_s: float | None) -> None:
        self.requests.labels(target=target, status="ok" if ok else "error").inc()
        if ok and total_s is not None:
            self.request_seconds.labels(target=target).observe(total_s)

    def observe_summary(self, s) -> None:
        labels = {"target": s.name, "engine": s.engine, "quant": s.quant, "family": s.family}
        for gauge, value in (
            (self.tokens_per_second, s.tokens_per_s), (self.ttft_seconds, s.ttft_p50), (self.quality, s.quality),
            (self.memory_mb, s.memory_mb), (self.load_seconds, s.load_s),
        ):
            if value is not None:
                gauge.labels(**labels).set(value)
