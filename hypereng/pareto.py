# Copyright 2026 HyperEng-PLE Authors
# Licensed under the Apache License, Version 2.0

"""Pareto cost optimization, prompt-cache alignment, context compaction, and telemetry (Capabilities 19-32)."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
from typing import Any


# Official PLE Stage 2 Pareto pricing ($ per 1M tokens: input, output, cached_input)
MODEL_PRICING: dict[str, tuple[float, float, float]] = {
    "gemini-4-carbon": (4.00, 20.00, 0.20),
    "gemini-4-neon": (3.00, 15.00, 0.15),
    "gemini-4-hydrogen": (1.50, 7.50, 0.075),
    "gemini-4-argon": (4.00, 20.00, 0.20),
    "gemini-3.8-flash": (1.50, 7.50, 0.15),
    "gemini-3.1-pro-preview": (2.00, 12.00, 0.20),
    "gemma-4-26b": (0.15, 0.60, 0.015),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "gpt-oss-120b": (0.09, 0.36, 0.09),
    "glm-5.2": (1.40, 4.40, 0.14),
    "llama-4-maverick": (0.35, 1.15, 0.35),
}


@dataclass
class CostTelemetry:
    model_name: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    tool_calls: int = 0
    cache_hits: int = 0
    step_history: list[dict[str, Any]] = field(default_factory=list)

    def add_usage(self, inp: int, out: int, cached: int = 0) -> None:
        self.input_tokens += max(0, inp)
        self.output_tokens += max(0, out)
        self.cache_read_tokens += max(0, cached)

    def estimated_cost_usd(self) -> float:
        key = self.model_name.replace("google-cloud/", "")
        in_p, out_p, cache_p = MODEL_PRICING.get(key, (2.00, 10.00, 0.20))
        uncached_in = max(0, self.input_tokens - self.cache_read_tokens)
        return (
            (uncached_in * in_p)
            + (self.cache_read_tokens * cache_p)
            + (self.output_tokens * out_p)
        ) / 1_000_000.0


class ToolMemoizer:
    """Deduplicates identical read-only tool calls to cut redundant tokens and latency."""

    def __init__(self) -> None:
        self._cache: dict[str, str] = {}

    @staticmethod
    def _key(name: str, args: dict[str, Any]) -> str:
        raw = f"{name}:{sorted(args.items())}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, name: str, args: dict[str, Any]) -> str | None:
        return self._cache.get(self._key(name, args))

    def put(self, name: str, args: dict[str, Any], result: str) -> None:
        if len(self._cache) > 256:
            self._cache.clear()
        self._cache[self._key(name, args)] = result

    def invalidate_all(self) -> None:
        self._cache.clear()


def compact_output(text: str, max_chars: int = 4200) -> str:
    """Surgically compact oversized tool output while preserving head & tail."""
    if len(text) <= max_chars:
        return text
    head = max_chars // 2
    tail = max_chars - head - 120
    omitted = len(text) - head - tail
    return (
        f"{text[:head]}\n\n"
        f"... [HyperEng ContextCompactor omitted {omitted} chars — use read_lines or rg for specific sections] ...\n\n"
        f"{text[-tail:]}"
    )


def choose_reasoning_effort(phase: str, default_mode: str = "adaptive") -> str:
    """Adaptive reasoning effort routing to optimize performance-cost Pareto frontier."""
    if default_mode in ("low", "medium", "high"):
        return default_mode
    if phase in ("scout", "format_check"):
        return "low"
    if phase in ("compute", "verify", "repair"):
        return "high"
    return "medium"
