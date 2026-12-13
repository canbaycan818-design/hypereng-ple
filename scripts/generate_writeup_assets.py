# Copyright 2026 HyperEng-PLE Authors
# Licensed under the Apache License, Version 2.0

"""Generate Stage-1 Kaggle Writeup figures & discipline telemetry from artifacts/."""

from __future__ import annotations

import json
import pathlib
from typing import Any

import matplotlib.pyplot as plt


def summarize_artifacts(artifacts_dir: pathlib.Path) -> list[dict[str, Any]]:
    """Read manifest.json and task directories to extract real dev-set metrics."""
    rows: list[dict[str, Any]] = []
    if not artifacts_dir.exists():
        return rows
    for entry in sorted(artifacts_dir.iterdir()):
        if not entry.is_dir():
            continue
        score = None
        cost = None
        for fname in ("result.json", "summary.json", "metrics.json"):
            fpath = entry / fname
            if fpath.exists():
                try:
                    data = json.loads(fpath.read_text(encoding="utf-8"))
                    score = data.get("score", score)
                    cost = data.get("cost_usd", data.get("cost", cost))
                except Exception:
                    pass
        rows.append({"task": entry.name, "score": score, "cost_usd": cost})
    return rows


def plot_architecture(out_path: pathlib.Path) -> None:
    """Render clean publication-grade HyperEng-PLE architecture diagram."""
    fig, ax = plt.subplots(figsize=(11, 5.2), dpi=180)
    ax.set_facecolor("#0b1020")
    fig.patch.set_facecolor("#0b1020")
    ax.axis("off")

    boxes = [
        (0.04, 0.58, 0.19, 0.28, "#1e293b", "#38bdf8", "1. Discipline Router\n& Stable Cache Prefix\n(ASCE / NEC / ASHRAE)"),
        (0.28, 0.58, 0.19, 0.28, "#1e293b", "#a78bfa", "2. Phase 1: Scout\nSurgical Lines + MCP\n(<3KB Context)"),
        (0.52, 0.58, 0.20, 0.28, "#1e293b", "#34d399", "3. Compute & CAD\nPython NumPy/SciPy\nSymPy + Unit Guard"),
        (0.77, 0.58, 0.19, 0.28, "#1e293b", "#f97316", "4. Independent Verifier\nDeliverable & Repair\nTime-Left Guard"),
        (0.18, 0.14, 0.64, 0.24, "#111827", "#f43f5e", "Pareto Cost & Prompt-Cache Engine (10x Cached Input + Context Compactor + Memoizer)"),
    ]
    for x, y, w, h, fc, ec, txt in boxes:
        rect = plt.Rectangle((x, y), w, h, facecolor=fc, edgecolor=ec, linewidth=2.0)
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h / 2, txt, color="white", ha="center", va="center", fontsize=9.5, fontweight="bold")

    for x0, x1 in ((0.23, 0.28), (0.47, 0.52), (0.72, 0.77)):
        ax.annotate("", xy=(x1, 0.72), xytext=(x0, 0.72), arrowprops={"arrowstyle": "->", "color": "#94a3b8", "lw": 2})

    ax.text(0.5, 0.93, "HyperEng-PLE: Multi-Phase Pareto-Optimal Physical-Engineering Harness", color="white", ha="center", fontsize=13, fontweight="bold")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)


if __name__ == "__main__":
    root = pathlib.Path(__file__).resolve().parent.parent
    plot_architecture(root / "docs" / "fig1_architecture.png")
    print("Generated docs/fig1_architecture.png")
