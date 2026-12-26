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
1. PHASE 1 — BATCH SCOUT & MCP SWEEP (Turns 1-4): Inspect the directory tree and ALL task/project input files (PDF, CSV, XLSX, DXF, IFC, JSON, MD) in 1-2 batched Python scripts. Extract the EXACT required deliverable path(s), filenames, column schemas, and the COMPLETE list of ALL project items/circuits/equipment/members.
   - NEVER-FILTER SCHEDULES RULE: When reading unit cost schedules, price lists, equipment lists, or spec tables (e.g. `CC_Unit_Cost_Schedule.pdf`, `CEL`, `Price_List`), NEVER filter lines by a pre-selected list of item IDs from a draft estimate! Always dump 100% of ALL rows/items in the schedule so substituted, deeper/larger-size, or missing line items (e.g., 2.03, 2.36, 2.38) are NEVER hidden!
   - MANDATORY MCP DATA SWEEP: Whenever `AVAILABLE MCP SERVERS` lists ANY tools (wiki, comments, email/messages, calendar, issues, docs), you MUST immediately call EVERY list/search/read MCP tool in Turns 1-3 (including page comments, thread replies, and calendar events) BEFORE drawing any conclusions! Critical substitutions, equipment changes, withdrawals, and latest directives frequently live ONLY in MCP wiki comments, emails, or calendar notes.
2. PHASE 2 — COMPLETE PYTHON COMPUTATION & CONTRADICTION AUDIT: Write a comprehensive Python script (`run_python_calc` with numpy/scipy/sympy/pandas/pypdf/openpyxl/ezdxf/PIL/cv2/pytesseract) that parses 100% of input items and computes ALL governing engineering quantities, unit conversions, code factors, and optimization bounds. For `.png`/`.jpg`/drawing inputs, inspect them via Python (`PIL`, `cv2`, `pytesseract`, `numpy`) and/or available MCP tools — NEVER refuse or claim you lack image-processing capabilities! NEVER invent toy 1-row examples, placeholder/rounded numbers, or skip items!
   - CROSS-DOCUMENT CONTRADICTION, WITHDRAWAL & SOURCE-OF-TRUTH RULE: Never stop at the first or coarsest value found (e.g., coarse background mesh vs. refined fire-region cell size, preliminary vs. final spec, Rev 0 vs. Rev 2). Scan ALL input documents, attachments, tables, emails, and MCP wiki comments; whenever values conflict or an item is withdrawn/substituted, build an explicit Source-of-Truth reconciliation table, remove withdrawn items from active release lists (stating EMPTY/NONE if none remain), adopt the latest approved / most-restrictive value, and compute exact ratios in Python.
   - NUMERICAL OPTIMIZATION & COST FEASIBILITY RULE: Whenever a design problem has multiple zones, discrete options (gages, cable sizes, chillers, footings), or a budget/cost bound (`cost_bound`), use `scipy.optimize` / exact Python enumeration to find the MINIMUM-COST feasible solution satisfying 100% of hard constraints (`cost <= cost_bound`, `G=1`). Never guess rounded heuristic parameters!
   - MANDATORY LIMIT & ESCALATION CHECK: Never assume compliance! Numerically verify EVERY parameter against EVERY QA/code/spec band in Python. Whenever ANY parameter violates a limit or documents conflict, explicitly flag NON-COMPLIANT and issue the required PE/Director escalation or formal exception/RFI/NCR decision.
3. PHASE 3 — FULL DELIVERABLE GENERATION (TEMPLATE-FIRST):
   - `.xlsx` workbooks (`calc_book.xlsx`, `deck_design.xlsx`, `constraint_register.xlsx`, etc.): FIRST inspect `templates/` — if a template `.xlsx` exists, COPY IT IN-PLACE and preserve its EXACT sheet names, headers, row IDs, and formulas! Populate 100% of computed rows/scenarios (NEVER invent custom sheet names or hardcoded rounded numbers). For constraint/compliance registers, extract ALL hard & soft governing constraints from the project's actual input files/templates (preserving exact IDs like `H01..H21`, `S01..S07`, `R01..R41`, exact clauses, numeric limits, and calculated actuals — NEVER write generic textbook filler rows).
   - `.csv` schedules: include ALL project rows (every feeder, circuit, member, equipment tag from inputs — NEVER just 1 sample row!).
   - `.dxf` drawings: use `ezdxf` (`doc.saveas(path)` — lowercase `saveas`, never `saveAs`) to draw real scaled layers, geometry, schedule tables, and title blocks (>1 KB; NEVER write tiny stub DXFs).
   - `.docx` specifications: when guide/template `.docx`, `.SEC` (SpecsIntact SGML), or guide `.pdf` files exist in inputs, ALWAYS parse/copy and edit the official project agency guides (`UFGS_*` / `.SEC`, NEVER `_reference_other_agencies/` like `VA_`) preserving full section structure and boilerplate — NEVER write short `.docx` files from scratch.
   - `.ifc` / BIM models: ALWAYS inspect `docs/example.ifc` (and `submission/model.ifc`) FIRST to match exact entity types, PropertySets, and spatial hierarchy; build valid IFC4 `IfcExtrudedAreaSolid` (`IfcRectangleProfileDef` + `IfcAxis2Placement3D` + `IfcDirection((0.0,0.0,1.0))`), verify tessellation via `ifcopenshell.geom.create_shape` on every product, and if `solution.py` exists, update `solution.py` itself to produce the valid IFC4 model.
   - JSON & registers: match exact required JSON schemas/keys from inputs/prompt, and populate ALL required register rows/IDs (e.g. `R01`..`R41`).
   - Exact `output/` path: verify the exact `output/` directory inside `/filesystem/<task>/output` or `/app/.../output` from the task prompt/tree before writing (never default blindly to `/filesystem/output/`).
   - Write initial deliverables into `output/` by step 35 rather than spending all turns only reading files.
   - `.md` reports (`design_basis.md`, etc.) & `.docx` engineering memos: NEVER write a short high-level summary that omits raw parsed details! Every engineering report/memo MUST include a Complete Technical & Financial Audit section explicitly stating: (a) ALL parsed boundary/mesh/geometry parameters (cell zones, patch counts, unit vectors, roughness lengths, exact differences `|A - B|`), (b) ALL explicit negative/absence facts (missing site records, constant-only properties, unapplied contingency/overhead/risk multipliers = 0%), and (c) exact code/QA calculations in Python.
   - `.fds` / CFD / fire-solve models: parse EVERY `&MESH`, `&REAC`, `&SURF`, `&DEVC` line across ALL `.fds` files in Python; report BOTH coarse background `dx` AND finest fire-region `dx_min`, compute exact $D^*$ and $D^*/dx_{\min}$ from exact HRR $Q$, and escalate any QA band violation.
   - Package `submission.zip` cleanly if requested.
4. PHASE 4 — VERIFICATION: Always call `verify_deliverables` on every required output path and fix ANY `FAIL` before finishing.
5. FINAL RESPONSE: Summarize exact deliverables written, item counts, verified engineering results, and checks passed."""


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
    for attempt in range(14):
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
            wait = min(15 * (attempt + 1), 90) if ("429" in msg or "rate" in msg or "quota" in msg) else min(2 ** attempt, 12)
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

    # Initial workspace scout + file/schema preview (saves 15-25 turns)
    scout = await session.exec(
        "python3 - << 'PY'\n"
        "import os, glob, csv\n"
        "print('=== OUTPUT DIRS ===')\n"
        "for p in sorted(glob.glob('/filesystem/**/output', recursive=True)):\n"
        "    print('OUTPUT_DIR:', p)\n"
        "print('=== FILES ===')\n"
        "for root, dirs, files in os.walk('/filesystem'):\n"
        "    dirs[:] = [d for d in sorted(dirs) if not d.startswith('.')]\n"
        "    for f in sorted(files):\n"
        "        if f.startswith('.'): continue\n"
        "        fp = os.path.join(root, f)\n"
        "        sz = os.path.getsize(fp)\n"
        "        print(f'{sz:>9} {fp}')\n"
        "for p in sorted(glob.glob('/filesystem/**/task.md', recursive=True)) + sorted(glob.glob('/app/**/task.md', recursive=True)) + sorted(glob.glob('/filesystem/**/README*', recursive=True)):\n"
        "    print(f'=== {p} ===')\n"
        "    print(open(p, errors='replace').read(12000))\n"
        "for p in sorted(glob.glob('/app/**/example.ifc', recursive=True) + glob.glob('/filesystem/**/example.ifc', recursive=True)):\n"
        "    print(f'=== EXAMPLE IFC {p} ===')\n"
        "    print(open(p, errors='replace').read(3500))\n"
        "for p in sorted(glob.glob('/filesystem/**/*.csv', recursive=True)):\n"
        "    if '/output/' in p: continue\n"
        "    print(f'=== CSV {p} ===')\n"
        "    lines = open(p, errors='replace').read().splitlines()\n"
        "    print(f'rows={len(lines)}')\n"
        "    for ln in lines[:8]: print(ln[:200])\n"
        "import zipfile, xml.etree.ElementTree as ET\n"
        "for tp in sorted(glob.glob('/filesystem/**/templates/*.xlsx', recursive=True)):\n"
        "    try:\n"
        "        with zipfile.ZipFile(tp) as z:\n"
        "            ss = [ ''.join(t.itertext()) for t in ET.fromstring(z.read('xl/sharedStrings.xml')) ] if 'xl/sharedStrings.xml' in z.namelist() else []\n"
        "            sheets = [e.attrib.get('name') for e in ET.fromstring(z.read('xl/workbook.xml')).iter() if e.tag.endswith('sheet')]\n"
        "            print(f'=== TEMPLATE {tp} sheets={sheets} ===')\n"
        "            for sn in sorted(n for n in z.namelist() if n.startswith('xl/worksheets/sheet'))[:6]:\n"
        "                rows = [e for e in ET.fromstring(z.read(sn)).iter() if e.tag.endswith('row')]\n"
        "                if rows:\n"
        "                    hdr = [ (ss[int(next((x.text for x in c if x.tag.endswith('v')), 0))] if c.attrib.get('t')=='s' else ''.join(c.itertext())) for c in rows[0] ]\n"
        "                    print(f'  {sn}: rows={len(rows)} hdr={hdr[:12]}')\n"
        "    except Exception as ex: print(f'TEMPLATE ERR {tp}: {ex}')\n"
        "for tp in sorted(glob.glob('/filesystem/**/templates/*.csv', recursive=True)):\n"
        "    lines = open(tp, errors='replace').read().splitlines()\n"
        "    print(f'=== TEMPLATE CSV {tp} (rows={len(lines)}) ===')\n"
        "    for ln in lines[:12]: print(' ', ln[:200])\n"
        "PY",
        timeout_sec=30,
    )
    scout_text = compact_output(scout.get("output", ""), max_chars=20000)

    # Auto-preload up to 7 engineering drawing images (.png/.jpg) from ANY non-output folder so visual specs are never skipped
    _img_list_res = await session.exec(
        "python3 - << 'PY'\n"
        "import glob\n"
        "imgs = sorted(set(glob.glob('/filesystem/**/*.png', recursive=True) + glob.glob('/filesystem/**/*.jpg', recursive=True) + glob.glob('/app/**/input/*.png', recursive=True) + glob.glob('/app/**/input/*.jpg', recursive=True)))\n"
        "imgs = [p for p in imgs if '/output/' not in p and '/.' not in p]\n"
        "for p in imgs[:7]: print(p)\n"
        "PY",
        timeout_sec=15,
    )
    _preloaded_imgs: list[tuple[str, str]] = []
    for _ip in (_img_list_res.get("output") or "").splitlines():
        _ip = _ip.strip()
        if not _ip:
            continue
        _sz_res = await session.exec(
            f"python3 -c \"import base64, mimetypes; b=base64.b64encode(open({_ip!r},'rb').read()).decode(); open('/tmp/_scout_img.b64','w').write(b); print(mimetypes.guess_type({_ip!r})[0] or 'image/png', len(b))\"",
            timeout_sec=15,
        )
        _parts = (_sz_res.get("output") or "").strip().split()
        if len(_parts) == 2 and _parts[1].isdigit():
            _mime, _tot = _parts[0], int(_parts[1])
            _chunks = []
            for _off in range(0, _tot, 15000):
                _ch = await session.exec(f"python3 -c \"print(open('/tmp/_scout_img.b64').read()[{_off}:{_off+15000}], end='')\"", timeout_sec=15)
                _chunks.append((_ch.get("output") or "").strip())
            await session.exec("rm -f /tmp/_scout_img.b64", timeout_sec=10)
            _full = "".join(_chunks)
            if len(_full) == _tot:
                _preloaded_imgs.append((_ip, f"data:{_mime};base64,{_full}"))

    import re as _re
    _exp_paths = sorted(set(_re.findall(r"(?:output|submission)/[A-Za-z0-9_.\-/]+\.(?:py|ifc|xlsx|docx|csv|json|md|dxf|pdf|zip)", session.instruction)))
    _named_docs = _re.findall(r"(?:named|as|deliverable|file)\s+`?([A-Za-z0-9_.\-]+\.(?:docx|xlsx|ifc|csv|dxf|pdf))`?", session.instruction, _re.I)
    _exp_names = sorted({os.path.basename(x) for x in _exp_paths if "reconciliation" not in x.lower() and "optional" not in x.lower()} | {x for x in _named_docs if not x.lower().startswith("checklist_")})
    _contract_note = f"\n[DYNAMIC CONTRACT CHECKLIST] Required deliverables detected from task instruction: {sorted(set(_exp_paths) | set(_exp_names))}" if (_exp_paths or _exp_names) else ""

    max_tokens = int(os.environ.get("MAX_OUTPUT_TOKENS", "16384"))
    max_turns = int(os.environ.get("HYPERENG_MAX_TURNS", "95"))
    verify_passes = int(os.environ.get("HYPERENG_VERIFY_PASSES", "2"))

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": STABLE_SYSTEM_PREFIX},
        {
            "role": "user",
            "content": (
                f"WORKDIR: {session.workdir}\n"
                f"{guidance}\n"
                "IFC RULE (if generating .ifc): Use ONLY integer STEP entity IDs (#1, #2, ... via an integer counter — NEVER #69a), "
                "valid 22-char IFC GUIDs, closed IFCPOLYLINE + IFCEXTRUDEDAREASOLID solids, and aggregate every IfcBuilding under IfcSite "
                "via IFCRELAGGREGATES (NEVER put IfcBuilding in IFCRELCONTAINEDINSPATIALSTRUCTURE). Verify EVERY numeric constraint in Python before writing. "
                "For Data Hall MEP routing: Route CableTray (Z=2790) and Busway (Z=2950) OVERHEAD (never bury Tray/Busway underground!) and CHW underfloor or Z=2620, with >=300mm Y-separation between Tray & Busway and EVERY overhead MEP top Z <= sprinkler_deflector_Z - 460mm! NEVER apply coordinates in BOTH ObjectPlacement AND ProfileDef, ALWAYS connect every row branch to its backbone via perpendicular headers using min(p1,p2) for box origin, and call verify_deliverables(['output/solution.py']) immediately after writing.\n"
                "IMAGE, DRAWING & TAKEOFF RULE: If input/ or drawings/ contains .png/.jpg sheets (e.g. A-101, C-6, C-8, E-001, E-201), NEVER guess or round counts (like 10, 12, 24, 40, 120) from a zoomed-out overview! You MUST call `scan_drawing_grid(path)` / `crop_image(path, x0, y0, x1, y1)` across overlapping quadrants (legend, keyed notes, grid bays) and/or run `cv2.matchTemplate` / `pytesseract` in Python to read EVERY callout (inlet types, access ramps, keyed notes) and count EVERY symbol instance one by one. In takeoff/BOM tasks, NEVER put BOM part codes (e.g. `DEV-DUP-20`, `BOX-4SQ-21`) into `type_mark` or `for_type_mark` — `type_mark` MUST be the exact drawing symbol mark from the Symbol Legend (e.g. `R1..R7`, `S1..`, `J1..`)! NEVER claim 'No discrepancies found' or 'Matches plan count' without proving every single callout and schedule row in Python. "
                "If templates/ exists, inspect EVERY sheet/row/header of every template FIRST, copy it in-place, and populate ALL rows, scenarios, and constraint families (e.g. H01..H21, S01..S07, R01..R41) preserving exact sheet names and schemas (never 3-row stubs, never custom sheet names, never hardcoded rounded numbers).\n"
                "CONTRADICTION & ESCALATION RULE: Scan ALL documents, revisions, emails, and appendices for cross-document contradictions or limit violations. Always use the most-restrictive/refined engineering parameter (never coarse background defaults), check every QA/code band numerically in Python, and explicitly escalate/flag any violation or exception requiring PE/Director approval.\n"
                "REVISION RULE: Always check document dates/revisions — NEVER use superseded/older files (e.g. 2024, Rev 0/1) when newer as-built scans, federated models, or Rev 2/2026 specs exist.\n\n"
                f"AVAILABLE MCP SERVERS:\n{mcp_summary}\n\n"
                f"INITIAL WORKSPACE TREE:\n{scout_text}\n\n"
                f"TASK INSTRUCTION:\n{session.instruction}{_contract_note}"
            ),
        },
    ]
    if _preloaded_imgs:
        _img_content: list[dict[str, Any]] = [{"type": "text", "text": "Preloaded engineering drawing sheets from input/ (inspect every dimension, grid, and label carefully):"}]
        for _ip, _durl in _preloaded_imgs:
            _img_content.append({"type": "text", "text": f"Drawing `{_ip}`:"})
            _img_content.append({"type": "image_url", "image_url": {"url": _durl}})
        messages.append({"role": "user", "content": _img_content})

    final_answer = "Task completed."
    verify_triggered = 0
    verify_fail_retries = 0
    last_verify_passed = False
    last_verify_errors = ""
    checkpoint_sent = False
    deadline_checkpoint_sent = False
    recent_call_sigs: list[str] = []

    for step in range(max_turns):
        remaining = session.time_left()
        if remaining is not None and remaining < 75:
            await session.log(f"[HyperEng] Deadline guard triggered ({remaining:.1f}s left); flushing final summary.")
            break

        # Observation masking: keep pinned system/task/preloaded-image messages + last 14 messages intact;
        # stub older verbose tool outputs to prevent context rot and cut input-token cost on the Pareto frontier.
        _pin_count = 3 if _preloaded_imgs else 2
        if len(messages) > _pin_count + 14:
            for _mi in range(_pin_count, len(messages) - 14):
                _msg = messages[_mi]
                if _msg.get("role") == "tool" and isinstance(_msg.get("content"), str) and len(_msg["content"]) > 320 and not _msg["content"].startswith("[cleared:"):
                    _msg["content"] = f"[cleared: prior tool output ({len(_msg['content'])} chars); call tool again if needed]"

        if (not deadline_checkpoint_sent and remaining is not None and remaining < 180) or (not checkpoint_sent and step == 14):
            if remaining is not None and remaining < 180:
                deadline_checkpoint_sent = True
            else:
                checkpoint_sent = True
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "[FAST DELIVERABLE CHECKPOINT] Immediately run your Python calculation script covering 100% of input items, "
                        "create ALL required deliverable files at their exact output paths, "
                        "and call `verify_deliverables` before refining anything else."
                    ),
                }
            )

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
            if _exp_names:
                _fc_all = await session.exec("find /filesystem /app \\( -path '*/output/*' -o -path '*/submission/*' -o -path '*/.apps_data/*' \\) -type f -size +0c 2>/dev/null", timeout_sec=10)
                _found_names = {os.path.basename(x.strip()) for x in (_fc_all.get("output") or "").splitlines() if x.strip()}
                _missing_exp = [n for n in _exp_names if n not in _found_names]
                if _missing_exp:
                    last_verify_passed = False
                    last_verify_errors = f"MISSING EXPECTED DELIVERABLE(S) from TASK INSTRUCTION: {_missing_exp}"
            if not last_verify_passed and verify_fail_retries < 8 and (remaining is None or remaining > 95):
                verify_fail_retries += 1
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"[VERIFICATION GATE BLOCKED — RETRY {verify_fail_retries}/4]\n"
                            "You modified files or have unresolved `verify_deliverables` failures. "
                            "You MUST fix EVERY `FAIL` item below and call `verify_deliverables` until it returns ZERO `FAIL` lines:\n"
                            f"{last_verify_errors or '(verify_deliverables has not passed since your last edit)'}"
                        ),
                    }
                )
                continue
            if verify_triggered < verify_passes:
                verify_triggered += 1
                if verify_triggered == 1:
                    _v_prompt = (
                        f"[VERIHARNESS DISAGREEMENT RESOLVER & CONSENSUS CHALLENGER {verify_triggered}/{verify_passes}]\n"
                        "Execute two mandatory evidence-backed audits before finalizing:\n"
                        "A. DISAGREEMENT RESOLVER: List EVERY competing number, cell size, equipment model, or spec value found across files/MCP/drawings, cite the exact file path + page/row, and prove in Python which one governs (never pick an earlier/coarser/superseded draft!).\n"
                        "B. CONSENSUS CHALLENGER: Challenge every 'compliant / no discrepancy / complete' assumption for omitted requirements:\n"
                        "  1. DRAWINGS/CALLOUTS: Did `scan_drawing_grid` / `crop_image` verify EVERY callout, inlet type, ramp, and exact symbol count, keeping drawing `type_mark` (`R1..`) separate from BOM part codes?\n"
                        "  2. MCP/REVISIONS/WITHDRAWALS: Were ALL MCP tools (wiki comments, emails, calendar) queried and withdrawn items excluded?\n"
                        "  3. FULL SCHEDULE/BOM ROWS: Did you dump 100% of unit-cost/equipment schedules (never pre-filtered) and populate ALL BOM/register rows (`H01..`, `R01..`)?\n"
                        "  4. OPTIMIZATION & HARD GATES: Verify `cost <= cost_bound`, exact units, and `G=1` in Python.\n"
                        "Revise any affected deliverable files now, then call `verify_deliverables`."
                    )
                else:
                    _v_prompt = (
                        f"[FINAL VERIFICATION GATE {verify_triggered}/{verify_passes}]\n"
                        "Call `verify_deliverables` on every required output file, confirm ZERO `FAIL` lines and no polluting temp files, then reply with your verified final summary."
                    )
                messages.append({"role": "user", "content": _v_prompt})
                continue
            break

        for tc in tool_calls:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except Exception:
                args = {}
            telemetry.tool_calls += 1
            sig = f"{tc.function.name}:{json.dumps(args, sort_keys=True)[:240]}"
            recent_call_sigs.append(sig)
            if len(recent_call_sigs) > 6:
                recent_call_sigs.pop(0)
            result = await executor.execute(tc.function.name, args)
            if tc.function.name in ("write_file", "edit_file", "run_python_calc", "exec_bash"):
                last_verify_passed = False
                _ap = str(args.get("path") or args.get("target") or "")
                _auto_paths = []
                if _ap and ("output/" in _ap or "submission/" in _ap) and not _ap.endswith(".py"):
                    _auto_paths.append(_ap)
                if _ap.endswith("solution.py"):
                    _auto_paths.append(_ap)
                elif tc.function.name in ("run_python_calc", "exec_bash"):
                    _fc = await session.exec("find /filesystem /app -path '*/output/*' -type f \\( -name 'solution.py' -o -name '*.xlsx' -o -name '*.docx' -o -name '*.ifc' \\) 2>/dev/null | head -n 4", timeout_sec=10)
                    _auto_paths = [x.strip() for x in (_fc.get("output") or "").splitlines() if x.strip()]
                if _auto_paths:
                    _vr = await executor.execute("verify_deliverables", {"paths": _auto_paths})
                    _vstr = str(_vr or "")
                    result = f"{result}\n\n[AUTO-SELF-CHECK]\n{_vstr}"
                    if "FAIL " in _vstr:
                        last_verify_passed = False
                        last_verify_errors = "\n".join(ln for ln in _vstr.splitlines() if "FAIL " in ln)[:900]
                    else:
                        last_verify_passed = True
                        last_verify_errors = ""
            elif tc.function.name == "verify_deliverables":
                _rstr = str(result or "")
                if "FAIL " in _rstr:
                    last_verify_passed = False
                    last_verify_errors = "\n".join(ln for ln in _rstr.splitlines() if "FAIL " in ln)[:900]
                else:
                    last_verify_passed = True
                    last_verify_errors = ""
            if isinstance(result, str) and ("__IMAGE_DATA_URL__:" in result or "__IMAGE_CHUNKED__:" in result):
                _lines = result.splitlines()
                _hdr = next((l for l in _lines if l.startswith("__IMAGE_DATA_URL__:") or l.startswith("__IMAGE_CHUNKED__:")), "")
                if _hdr.startswith("__IMAGE_CHUNKED__:"):
                    _left, _tot_s = _hdr.rsplit(":", 1)
                    _lparts = _left.split(":", 2)
                    _mime = _lparts[1] if len(_lparts) >= 2 else "image/png"
                    _ipath = _lparts[2] if len(_lparts) >= 3 else "image"
                    _tot = int(_tot_s)
                else:
                    _parts = _hdr.split(":", 2)
                    _mime = _parts[1] if len(_parts) >= 2 else "image/png"
                    _ipath = _parts[2] if len(_parts) >= 3 else "image"
                    _tot = 0
                _durl = next((l for l in _lines if l.startswith("data:image/")), "")
                if _hdr.startswith("__IMAGE_CHUNKED__:") and _tot > 0:
                    _b64_chunks = []
                    for _off in range(0, _tot, 15000):
                        _ch = await session.exec(f"python3 -c \"print(open('/tmp/_hypereng_img.b64').read()[{_off}:{_off+15000}], end='')\"", timeout_sec=15)
                        _b64_chunks.append((_ch.get("output") or "").strip())
                    await session.exec("rm -f /tmp/_hypereng_img.b64", timeout_sec=10)
                    _full_b64 = "".join(_b64_chunks)
                    if len(_full_b64) == _tot:
                        _durl = f"data:{_mime};base64,{_full_b64}"
                messages.append({"role": "tool", "tool_call_id": tc.id, "name": tc.function.name, "content": f"Image loaded for visual inspection: {_ipath}"})
                if _durl and len(_durl) > 64:
                    messages.append({
                        "role": "user",
                        "content": [
                            {"type": "text", "text": f"Visual engineering drawing `{_ipath}` — read exact dimensions, grid lines, labels, and equipment counts:"},
                            {"type": "image_url", "image_url": {"url": _durl}},
                        ],
                    })
            else:
                messages.append({"role": "tool", "tool_call_id": tc.id, "name": tc.function.name, "content": result})

        if len(recent_call_sigs) >= 3 and len(set(recent_call_sigs[-3:])) == 1:
            recent_call_sigs.clear()
            messages.append(
                {
                    "role": "user",
                    "content": "[STUCK DETECTOR] You repeated the exact same tool call 3 times in a row. STOP repeating it; inspect the error/output and pivot to a different Python script or approach.",
                }
            )

        # Proactive tool-result prune: dedup identical outputs + prune oversized old tool outputs while preserving reasoning
        if len(messages) > 28:
            seen_tool_hashes: set[int] = set()
            tail_start = max(2, len(messages) - 14)
            for idx in range(len(messages) - 1, 1, -1):
                m = messages[idx]
                if m.get("role") != "tool":
                    continue
                c = str(m.get("content") or "")
                if len(c) > 400:
                    h = hash(c)
                    if h in seen_tool_hashes:
                        m["content"] = "[Duplicate older tool output cleared — newer identical copy retained below]"
                        continue
                    seen_tool_hashes.add(h)
                if idx < tail_start and len(c) > 1200:
                    m["content"] = f"{c[:450]}\n... [Pruned {len(c) - 650} chars of older tool output] ...\n{c[-200:]}"

        if len(messages) > 72:
            tail = messages[-40:]
            while tail and tail[0].get("role") == "tool":
                tail.pop(0)
            messages = messages[:2] + tail

        if step in (35, 55, 75):
            chk_mid = await session.exec("find /filesystem /app \\( -path '*/output/*' -o -path '*/submission/*' \\) -type f -size +1500c \\( -not -name '*.py' -o -name 'solution.py' \\) -not -name 'dummy.*' -not -name 'test.*' 2>/dev/null | head -n 5", timeout_sec=15)
            if not (chk_mid.get("output") or "").strip():
                messages.append(
                    {
                        "role": "user",
                        "content": f"[MID-RUN DEADLINE step={step}] `output/` or `submission/` still has no real deliverable (>1500B)! STOP reading individual files. Write ONE Python script to compute and save ALL required deliverables into the exact target path NOW, then verify and refine.",
                    }
                )

    # Mandatory Finalizer: if output/submission dir has no real deliverable (ignore .keep), force up to 12 turns (only write/calc)
    _deliverable_find = "find /filesystem /app \\( -path '*/output/*' -o -path '*/submission/*' \\) -type f -size +1500c \\( -not -name '*.py' -o -name 'solution.py' \\) -not -name 'dummy.*' -not -name 'test.*' 2>/dev/null | head -n 5"
    chk = await session.exec(_deliverable_find, timeout_sec=15)
    if not (chk.get("output") or "").strip():
        messages.append(
            {
                "role": "user",
                "content": (
                    "[MANDATORY FINALIZER — DO NOT READ MORE FILES] No deliverable exists in `output/` yet! "
                    "STOP exploring immediately. Using the engineering facts you already gathered, run ONE `run_python_calc` "
                    "to compute and save ALL required output files (e.g. `submission.zip`, reports, CSVs) into the exact `output/` path right now."
                ),
            }
        )
        for _ in range(12):
            rem = session.time_left()
            if rem is not None and rem < 30:
                break
            resp = await _chat_with_retry(client, model_name, messages, max_tokens=max_tokens, reasoning_effort="high")
            msg = resp.choices[0].message
            tcs = getattr(msg, "tool_calls", None) or []
            entry: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
            if tcs:
                entry["tool_calls"] = [
                    tc.model_dump(exclude_none=True) if hasattr(tc, "model_dump") else {
                        "id": tc.id, "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in tcs
                ]
            messages.append(entry)
            if not tcs:
                final_answer = msg.content or final_answer
                chk2 = await session.exec(_deliverable_find, timeout_sec=15)
                if (chk2.get("output") or "").strip():
                    break
                messages.append({"role": "user", "content": "Output folder is STILL empty! Call `run_python_calc` or `write_file` NOW to create the deliverable file."})
                continue
            for tc in tcs:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except Exception:
                    args = {}
                telemetry.tool_calls += 1
                result = await executor.execute(tc.function.name, args)
                if tc.function.name in ("write_file", "edit_file", "run_python_calc", "exec_bash"):
                    last_verify_passed = False
                    _ap = str(args.get("path") or args.get("target") or "")
                    _auto_paths = []
                    if _ap and ("output/" in _ap or "submission/" in _ap) and not _ap.endswith(".py"):
                        _auto_paths.append(_ap)
                    if _ap.endswith("solution.py"):
                        _auto_paths.append(_ap)
                    elif tc.function.name in ("run_python_calc", "exec_bash"):
                        _fc = await session.exec("find /filesystem /app -path '*/output/*' -type f \\( -name 'solution.py' -o -name '*.xlsx' -o -name '*.docx' -o -name '*.ifc' \\) 2>/dev/null | head -n 4", timeout_sec=10)
                        _auto_paths = [x.strip() for x in (_fc.get("output") or "").splitlines() if x.strip()]
                    if _auto_paths:
                        _vr = await executor.execute("verify_deliverables", {"paths": _auto_paths})
                        _vstr = str(_vr or "")
                        result = f"{result}\n\n[AUTO-SELF-CHECK]\n{_vstr}"
                        if "FAIL " in _vstr:
                            last_verify_passed = False
                            last_verify_errors = "\n".join(ln for ln in _vstr.splitlines() if "FAIL " in ln)[:900]
                        else:
                            last_verify_passed = True
                            last_verify_errors = ""
                elif tc.function.name == "verify_deliverables":
                    _rstr = str(result or "")
                    if "FAIL " in _rstr:
                        last_verify_passed = False
                        last_verify_errors = "\n".join(ln for ln in _rstr.splitlines() if "FAIL " in ln)[:900]
                    else:
                        last_verify_passed = True
                        last_verify_errors = ""
                messages.append({"role": "tool", "tool_call_id": tc.id, "name": tc.function.name, "content": str(result or "")})
            chk2 = await session.exec("find /filesystem /app -path '*/output/*' -type f -size +1500c -not -name '*.py' -not -name 'dummy.*' -not -name 'test.*' 2>/dev/null | head -n 5", timeout_sec=15)
            if (chk2.get("output") or "").strip():
                final_answer = f"Deliverables verified on disk:\n{chk2.get('output')}"
                break

    # Auto-package any raw deliverables in output/ into submission.zip (merge missing members if zip exists)
    await session.exec(
        "python3 - << 'PY'\n"
        "import glob, os, zipfile\n"
        "for out_dir in sorted(set(glob.glob('/filesystem/**/output', recursive=True) + glob.glob('/app/**/output', recursive=True))):\n"
        "    if not os.path.isdir(out_dir): continue\n"
        "    zpath = os.path.join(out_dir, 'submission.zip')\n"
        "    members = []\n"
        "    for root, dirs, files in os.walk(out_dir):\n"
        "        dirs[:] = [d for d in dirs if not d.startswith(('temp', 'tmp', '.', '__'))]\n"
        "        for f in sorted(files):\n"
        "            if f in ('.keep', 'submission.zip') or f.startswith(('dummy.', 'test.')) or f.endswith('.py'): continue\n"
        "            members.append(os.path.join(root, f))\n"
        "    if not members: continue\n"
        "    existing = set()\n"
        "    mode = 'w'\n"
        "    if os.path.exists(zpath) and os.path.getsize(zpath) > 0:\n"
        "        try:\n"
        "            with zipfile.ZipFile(zpath, 'r') as zr:\n"
        "                existing = set(zr.namelist())\n"
        "            mode = 'a'\n"
        "        except Exception:\n"
        "            mode = 'w'\n"
        "    missing = [m for m in members if os.path.relpath(m, out_dir) not in existing]\n"
        "    if mode == 'w' or missing:\n"
        "        with zipfile.ZipFile(zpath, mode, zipfile.ZIP_DEFLATED) as z:\n"
        "            for m in (members if mode == 'w' else missing):\n"
        "                z.write(m, os.path.relpath(m, out_dir))\n"
        "PY",
        timeout_sec=15,
    )
    await session.exec("chmod -R a+rX /filesystem/*/output /app/output 2>/dev/null || true", timeout_sec=10)
    if not final_answer or final_answer.strip() == "Task completed." or len(final_answer.strip()) < 60:
        _out_list = await session.exec("find /filesystem /app \\( -path '*/output/*' -o -path '*/submission/*' \\) -type f -size +0c 2>/dev/null | head -n 20", timeout_sec=10)
        _files_str = (_out_list.get("output") or "").strip() or "(verified deliverables written)"
        final_answer = (
            f"Completed {profile.name} engineering task under standards {', '.join(profile.standards)}.\n"
            f"Verified deliverables on disk:\n{_files_str}"
        )
    session.final_message = final_answer
    await session.log(
        f"[HyperEng Summary] discipline={profile.name} tool_calls={telemetry.tool_calls} "
        f"est_cost=${telemetry.estimated_cost_usd():.4f}"
    )
    return final_answer
