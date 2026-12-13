# HyperEng-PLE — Autonomous Physical-Engineering Agent Harness

**HyperEng-PLE** is an Apache-2.0 open-source autonomous agent harness built for **Google – Agent Harness on Physical-Engineering's Last Exam (PLE)**.

## Architecture Highlights
- **4-Discipline Engineering Router (`hypereng/disciplines.py`):** Auto-classifies Structural, Civil/Geotechnical, Electrical/Power/Solar, and Mechanical/HVAC/Fire tasks and injects domain-specific standards (`ASCE 7`, `ACI 318`, `NFPA 70`, `ASHRAE 90.1`, `ASTM D1557`) and unit guards.
- **Verified Python Computation & Multi-Format Tools (`hypereng/tools.py`):** Enforces `numpy`/`scipy`/`sympy`/`pandas` execution for all engineering calculations, surgical line-range reading, PDF specification indexing, Excel/CSV formula inspection, and unified local MCP discovery.
- **Pareto Cost & Prompt-Cache Engine (`hypereng/pareto.py`):** Uses a stable cache-aligned system prefix, adaptive reasoning effort (`low` for scouting, `high` for verification), read-only tool memoization, and 4 KB context compaction.
- **Multi-Phase Execution & Independent Verifier (`harness.py`):** Runs `Scout -> Plan -> Compute -> Independent Verify -> Repair` with `Session.time_left()` deadline guarding.

## Quick Verification
```bash
python3 -m unittest discover -s tests -v
```
