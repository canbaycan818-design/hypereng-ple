# Copyright 2026 HyperEng-PLE Authors
# Licensed under the Apache License, Version 2.0

"""HyperEng-PLE: 50-Capability Autonomous Physical-Engineering Agent Harness."""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any

from openai import AsyncOpenAI
import taskbridge

from hypereng.disciplines import build_discipline_guidance, classify_discipline
from hypereng.pareto import CostTelemetry, choose_reasoning_effort, compact_output
from hypereng.tools import TOOL_DEFINITIONS, ToolExecutor


STABLE_SYSTEM_PREFIX = """You are HyperEng-PLE, an elite autonomous physical-engineering agent solving multi-hour structural, civil, electrical, and mechanical engineering tasks inside an isolated Linux container (no internet).

OPERATING PROTOCOL (MANDATORY):
1. PHASE 1 — SCOUT: First inspect the working directory tree (`find . -maxdepth 3 -not -path '*/.*'`), read the complete task instruction, and check all available MCP tools.
2. PHASE 2 — PLAN: Identify every required deliverable path, exact filename, file format, governing code/standard, and unit system (SI vs Imperial).
3. PHASE 3 — COMPUTE & BUILD: NEVER do multi-step arithmetic, unit conversions, load combinations, life-cycle NPV, or cable/hydraulic sizing in your head. ALWAYS write and execute `run_python_calc` scripts (numpy/scipy/sympy/pandas) to compute and verify every number.
4. PHASE 4 — SURGICAL READING: Use `read_lines`, `inspect_pdf`, or `inspect_spreadsheet` instead of dumping entire huge files into context.
5. PHASE 5 — INDEPENDENT VERIFICATION: Before finishing, call `verify_deliverables` on every requested output path, confirm zero missing/empty files, verify units and physical safety factors, and fix any discrepancy immediately.
6. FINAL RESPONSE: Summarize exact deliverables written, verified key engineering results, and Python checks passed."""


def _build_client() -> tuple[AsyncOpenAI, str]:
    base_url = os.environ.get("MODEL_BASE_URL") or os.environ.get("OPENAI_BASE_URL", "")
    api_key = os.environ.get("MODEL_API_KEY") or os.environ.get("OPENAI_API_KEY", "unused")
    model = os.environ.get("MODEL_NAME") or os.environ.get("MODEL_API", "gemini-4-neon")
    model = model.replace("google-cloud/", "")
    client = AsyncOpenAI(base_url=base_url or None, api_key=api_key)
    return client, model


async def _chat_with_retry(
    client: AsyncOpenAI,
    model: str,
    messages: list[dict[str, Any]],
    max_tokens: int,
    reasoning_effort: str,
) -> Any:
    last_err: Exception | None = None
    for attempt in range(6):
        try:
            kwargs: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "tools": TOOL_DEFINITIONS,
                "max_tokens": max_tokens,
            }
            if reasoning_effort in ("low", "medium", "high"):
                kwargs["reasoning_effort"] = reasoning_effort
            return await client.chat.completions.create(**kwargs)
        except Exception as exc:
            last_err = exc
            msg = str(exc).lower()
            wait = min(15 * (attempt + 1), 60) if ("429" in msg or "rate" in msg or "quota" in msg) else min(2 ** attempt, 8)
            await asyncio.sleep(wait)
    raise RuntimeError(f"Model call failed after retries: {last_err}")


async def solve(session: taskbridge.Session) -> str:
    """Solve one PLE physical-engineering task via multi-phase verified execution."""
    client, model_name = _build_client()
    telemetry = CostTelemetry(model_name=model_name)
    executor = ToolExecutor(session)

    profile = classify_discipline(session.instruction)
    guidance = build_discipline_guidance(profile)
    mcp_summary = await executor.discover_mcp_tools()

    # Initial workspace scout (zero extra LLM turn needed)
    scout = await session.exec("ls -la && find . -maxdepth 3 -not -path '*/.*' | head -n 120", timeout_sec=30)
    scout_text = compact_output(scout.get("output", ""), max_chars=3000)

    max_tokens = int(os.environ.get("MAX_OUTPUT_TOKENS", "16384"))
    max_turns = int(os.environ.get("HYPERENG_MAX_TURNS", "48"))
    verify_passes = int(os.environ.get("HYPERENG_VERIFY_PASSES", "2"))

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": STABLE_SYSTEM_PREFIX},
        {
            "role": "user",
            "content": (
                f"WORKDIR: {session.workdir}\n"
                f"{guidance}\n\n"
                f"AVAILABLE MCP SERVERS:\n{mcp_summary}\n\n"
                f"INITIAL WORKSPACE TREE:\n{scout_text}\n\n"
                f"TASK INSTRUCTION:\n{session.instruction}"
            ),
        },
    ]

    final_answer = "Task completed."
    verify_triggered = 0

    for step in range(max_turns):
        remaining = session.time_left()
        if remaining is not None and remaining < 120:
            await session.log(f"[HyperEng] Deadline guard triggered ({remaining:.1f}s left); flushing final summary.")
            break

        phase = "scout" if step < 2 else ("verify" if verify_triggered > 0 else "compute")
        effort = choose_reasoning_effort(phase, os.environ.get("REASONING_EFFORT", "adaptive"))

        resp = await _chat_with_retry(client, model_name, messages, max_tokens=max_tokens, reasoning_effort=effort)
        usage = getattr(resp, "usage", None)
        if usage:
            inp = int(getattr(usage, "prompt_tokens", 0) or 0)
            out = int(getattr(usage, "completion_tokens", 0) or 0)
            details = getattr(usage, "prompt_tokens_details", None)
            cached = int(getattr(details, "cached_tokens", 0) or 0) if details else 0
            telemetry.add_usage(inp, out, cached)
            await session.usage(model_name, inp, out, cached)

        msg = resp.choices[0].message
        tool_calls = getattr(msg, "tool_calls", None) or []

        assistant_entry: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
        if tool_calls:
            assistant_entry["tool_calls"] = [
                tc.model_dump(exclude_none=True) if hasattr(tc, "model_dump") else {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in tool_calls
            ]
        messages.append(assistant_entry)

        if not tool_calls:
            final_answer = msg.content or final_answer
            if verify_triggered < verify_passes:
                verify_triggered += 1
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"[INDEPENDENT VERIFIER PASS {verify_triggered}/{verify_passes}]\n"
                            "Before finishing: (1) Call `verify_deliverables` on every required output file, "
                            "(2) Re-check all units, safety factors, and Python numerical assertions, "
                            "(3) Confirm no temporary files pollute deliverables. Reply with your verified final summary."
                        ),
                    }
                )
                continue
            break

        for tc in tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except Exception:
                args = {}
            telemetry.tool_calls += 1
            result = await executor.execute(tc.function.name, args)
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})

        # Keep conversation compact to protect cache & context window
        if len(messages) > 28:
            messages = messages[:2] + messages[-22:]

    session.final_message = final_answer
    await session.log(
        f"[HyperEng Summary] discipline={profile.name} tool_calls={telemetry.tool_calls} "
        f"est_cost=${telemetry.estimated_cost_usd():.4f}"
    )
    return final_answer
