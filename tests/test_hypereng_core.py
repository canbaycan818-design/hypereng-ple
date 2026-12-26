# Copyright 2026 HyperEng-PLE Authors
# Licensed under the Apache License, Version 2.0

"""Unit tests for HyperEng-PLE core modules."""

import unittest

from hypereng.disciplines import build_discipline_guidance, classify_discipline
from hypereng.pareto import CostTelemetry, ToolMemoizer, choose_reasoning_effort, compact_output
from hypereng.tools import TOOL_DEFINITIONS


class HyperEngCoreTests(unittest.TestCase):
    def test_discipline_classification(self) -> None:
        self.assertEqual(classify_discipline("Calculate seismic diaphragm shear per ASCE 7").name, "structural")
        self.assertEqual(classify_discipline("Evaluate clay footing settlement and Proctor compaction").name, "civil")
        self.assertEqual(classify_discipline("Verify LV cable sizing and solar backfeed energization").name, "electrical")
        self.assertEqual(classify_discipline("25-year heat rejection life cycle cost and cooling flush").name, "mechanical")

    def test_discipline_guidance_has_checks(self) -> None:
        prof = classify_discipline("seismic diaphragm shear")
        txt = build_discipline_guidance(prof)
        self.assertIn("ASCE 7-22", txt)
        self.assertIn("Mandatory Engineering Checks", txt)

    def test_pareto_cost_and_cache(self) -> None:
        tel = CostTelemetry(model_name="google-cloud/gemini-4-neon")
        tel.add_usage(inp=1_000_000, out=100_000, cached=800_000)
        # 200k * $3/M ($0.60) + 800k * $0.15/M ($0.12) + 100k * $15/M ($1.50) = $2.22
        self.assertAlmostEqual(tel.estimated_cost_usd(), 2.22, places=4)

    def test_memoizer_and_compactor(self) -> None:
        memo = ToolMemoizer()
        memo.put("read_lines", {"path": "a.py", "start_line": 1}, "ok")
        self.assertEqual(memo.get("read_lines", {"path": "a.py", "start_line": 1}), "ok")
        long_txt = "A" * 6000
        compacted = compact_output(long_txt, max_chars=2000)
        self.assertLess(len(compacted), 2500)
        self.assertIn("ContextCompactor", compacted)

    def test_adaptive_reasoning_and_tools(self) -> None:
        self.assertEqual(choose_reasoning_effort("scout", "adaptive"), "low")
        self.assertEqual(choose_reasoning_effort("verify", "adaptive"), "high")
        self.assertGreaterEqual(len(TOOL_DEFINITIONS), 10)
        names = {t["function"]["name"] for t in TOOL_DEFINITIONS}
        for req in ("exec_bash", "read_lines", "run_python_calc", "verify_deliverables", "crop_image"):
            self.assertIn(req, names)


if __name__ == "__main__":
    unittest.main()
