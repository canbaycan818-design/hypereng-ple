# Copyright 2026 HyperEng-PLE Authors
# Licensed under the Apache License, Version 2.0

"""Engineering tools operating on taskbridge.Session (Capabilities 7-16, 27-28, 38-40)."""

from __future__ import annotations

import json
import shlex
from typing import Any

import taskbridge
from hypereng.pareto import ToolMemoizer, compact_output


TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "exec_bash",
            "description": "Execute a bash command inside the task Linux container (no internet). Use rg/ls/find/python3.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Bash command to run"},
                    "timeout_sec": {"type": "integer", "description": "Timeout in seconds (default 120)"},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_lines",
            "description": "Surgically read a line range from a file inside the task container.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "start_line": {"type": "integer", "default": 1},
                    "end_line": {"type": "integer", "default": 180},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write or overwrite a file in the task container.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_python_calc",
            "description": "Run a Python engineering calculation script (numpy/scipy/sympy/pandas) inside the task container to compute and verify exact numbers & units.",
            "parameters": {
                "type": "object",
                "properties": {
                    "script": {"type": "string", "description": "Complete Python script printing verified numbers and units."},
                },
                "required": ["script"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_spreadsheet",
            "description": "Inspect sheet names, dimensions, headers, and sample rows of an .xlsx or .csv file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "inspect_pdf",
            "description": "Extract page count and search or read pages from a PDF specification inside the task container.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "query": {"type": "string", "description": "Optional keyword to locate relevant pages"},
                    "max_pages": {"type": "integer", "default": 6},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "call_mcp_tool",
            "description": "Invoke a tool on one of the task container's local MCP servers (CAD, spreadsheet, docs, email).",
            "parameters": {
                "type": "object",
                "properties": {
                    "server_name": {"type": "string"},
                    "tool_name": {"type": "string"},
                    "arguments": {"type": "object"},
                },
                "required": ["server_name", "tool_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "verify_deliverables",
            "description": "Verify that deliverable files exist, are non-empty, and report their sizes and first/last lines.",
            "parameters": {
                "type": "object",
                "properties": {
                    "paths": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["paths"],
            },
        },
    },
]


class ToolExecutor:
    """Executes tool calls on a taskbridge.Session with memoization and failure memory."""

    def __init__(self, session: taskbridge.Session) -> None:
        self.session = session
        self.memo = ToolMemoizer()
        self.mcp_clients: dict[str, taskbridge.MCPClient] = {}
        self.failures: list[str] = []

    async def discover_mcp_tools(self) -> str:
        """Discover all local MCP servers and summarize their tools concisely."""
        servers = getattr(self.session, "mcp_servers", None) or []
        if not servers:
            return "No local MCP servers exposed for this task."
        items: list[tuple[str, str]] = []
        if isinstance(servers, dict):
            for name, cfg in servers.items():
                url = cfg.get("url") if isinstance(cfg, dict) else str(cfg)
                if url:
                    items.append((str(name), str(url)))
        elif isinstance(servers, list):
            for idx, entry in enumerate(servers):
                if isinstance(entry, dict):
                    name = str(entry.get("name") or entry.get("id") or f"mcp_{idx}")
                    url = str(entry.get("url") or "")
                    if url:
                        items.append((name, url))
                elif isinstance(entry, str) and entry:
                    items.append((f"mcp_{idx}", entry))

        lines: list[str] = []
        for name, url in items:
            try:
                client = taskbridge.MCPClient(self.session, url)
                await client.initialize()
                tools = await client.list_tools()
                self.mcp_clients[name] = client
                tool_names = [t.get("name", "?") for t in tools]
                lines.append(f"- MCP '{name}': tools={tool_names}")
            except Exception as exc:
                lines.append(f"- MCP '{name}': unavailable ({exc})")
        return "\n".join(lines) if lines else "No active MCP tools found."

    async def execute(self, name: str, args: dict[str, Any]) -> str:
        read_only = name in ("read_lines", "inspect_spreadsheet", "inspect_pdf", "verify_deliverables")
        if read_only:
            cached = self.memo.get(name, args)
            if cached is not None:
                return f"[Memoized Cache Hit]\n{cached}"

        try:
            res = await self._dispatch(name, args)
        except Exception as exc:
            err = f"Tool '{name}' error: {exc}"
            self.failures.append(err)
            return err

        compacted = compact_output(res)
        if read_only:
            self.memo.put(name, args, compacted)
        elif name in ("write_file", "exec_bash"):
            self.memo.invalidate_all()
        return compacted

    async def _dispatch(self, name: str, args: dict[str, Any]) -> str:
        if name == "exec_bash":
            cmd = str(args["command"])
            timeout = int(args.get("timeout_sec", 120))
            out = await self.session.exec(cmd, timeout_sec=timeout)
            return f"exit_code={out.get('exit_code')} timed_out={out.get('timed_out')}\n{out.get('output', '')}"

        if name == "read_lines":
            path = shlex.quote(str(args["path"]))
            s = max(1, int(args.get("start_line", 1)))
            e = max(s, int(args.get("end_line", s + 179)))
            cmd = f"nl -ba {path} | sed -n '{s},{e}p'"
            out = await self.session.exec(cmd, timeout_sec=30)
            return out.get("output", "") or f"(empty or missing: {path})"

        if name == "write_file":
            path = str(args["path"])
            content = str(args["content"])
            await self.session.write_file(path, content)
            return f"Wrote {len(content)} bytes to {path}"

        if name == "run_python_calc":
            script = str(args["script"])
            tmp_path = "/tmp/_hypereng_calc.py"
            await self.session.write_file(tmp_path, script)
            out = await self.session.exec(f"python3 {tmp_path} && rm -f {tmp_path}", timeout_sec=90)
            return f"exit_code={out.get('exit_code')}\n{out.get('output', '')}"

        if name == "inspect_spreadsheet":
            path = str(args["path"])
            py = (
                "import csv, zipfile, xml.etree.ElementTree as ET\n"
                f"p = {path!r}\n"
                "if p.endswith('.csv'):\n"
                "    with open(p, newline='', encoding='utf-8', errors='replace') as f:\n"
                "        rows = list(csv.reader(f))\n"
                "    print('CSV rows:', len(rows))\n"
                "    for i, r in enumerate(rows[:15], 1): print(i, r)\n"
                "else:\n"
                "    with zipfile.ZipFile(p) as z:\n"
                "        ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}\n"
                "        ss = []\n"
                "        if 'xl/sharedStrings.xml' in z.namelist():\n"
                "            root = ET.fromstring(z.read('xl/sharedStrings.xml'))\n"
                "            ss = [''.join(si.itertext()) for si in root]\n"
                "        sheets = sorted(n for n in z.namelist() if n.startswith('xl/worksheets/sheet') and n.endswith('.xml'))\n"
                "        print('Sheets:', sheets)\n"
                "        for s in sheets[:4]:\n"
                "            print('---', s, '---')\n"
                "            sroot = ET.fromstring(z.read(s))\n"
                "            for r in sroot.findall('.//m:row', ns)[:25]:\n"
                "                vals = []\n"
                "                for c in r.findall('m:c', ns):\n"
                "                    v = c.find('m:v', ns)\n"
                "                    t = c.attrib.get('t', '')\n"
                "                    val = v.text if v is not None else ''.join(c.itertext())\n"
                "                    if t == 's' and val.isdigit() and int(val) < len(ss): val = ss[int(val)]\n"
                "                    vals.append(f\"{c.attrib.get('r','')}:{val}\")\n"
                "                if any(x.split(':',1)[1] for x in vals): print(vals)\n"
            )
            return await self._dispatch("run_python_calc", {"script": py})

        if name == "inspect_pdf":
            path = str(args["path"])
            query = str(args.get("query", "")).strip().lower()
            max_pages = int(args.get("max_pages", 6))
            py = (
                "def read_pages(p):\n"
                "    try:\n"
                "        import pymupdf\n"
                "        doc = pymupdf.open(p)\n"
                "        return [page.get_text() or '' for page in doc]\n"
                "    except Exception:\n"
                "        from pypdf import PdfReader\n"
                "        r = PdfReader(p)\n"
                "        return [page.extract_text() or '' for page in r.pages]\n"
                f"pages = read_pages({path!r})\n"
                "print('Total pages:', len(pages))\n"
                f"q = {query!r}\n"
                "shown = 0\n"
                "for idx, txt in enumerate(pages, 1):\n"
                "    if not q or q in txt.lower():\n"
                "        print(f'=== Page {idx} ===\\n' + txt[:1600])\n"
                "        shown += 1\n"
                f"        if shown >= {max_pages}: break\n"
            )
            return await self._dispatch("run_python_calc", {"script": py})

        if name == "call_mcp_tool":
            srv = str(args["server_name"])
            tname = str(args["tool_name"])
            targs = args.get("arguments") or {}
            client = self.mcp_clients.get(srv)
            if not client:
                return f"Unknown MCP server '{srv}'. Available: {list(self.mcp_clients.keys())}"
            res = await client.call_tool(tname, targs)
            return json.dumps(res, ensure_ascii=False, default=str)

        if name == "verify_deliverables":
            paths = [str(p) for p in args.get("paths", [])]
            py = (
                "import csv, io, json, os, re, zipfile\n"
                "def _check_bytes(n, data, bad):\n"
                "    if len(data) == 0:\n"
                "        bad.append(f'{n}: 0 bytes')\n"
                "        return\n"
                "    if n.endswith('.xlsx'):\n"
                "        try: zipfile.ZipFile(io.BytesIO(data)).testzip()\n"
                "        except Exception as e: bad.append(f'{n}: invalid xlsx ({e})')\n"
                "    elif n.endswith('.docx'):\n"
                "        try:\n"
                "            with zipfile.ZipFile(io.BytesIO(data)) as dz:\n"
                "                xml = dz.read('word/document.xml').decode('utf-8', 'replace')\n"
                "                txt = re.sub(r'<[^>]+>', ' ', xml).strip()\n"
                "                if len(txt) < 2000 or len(data) < 8000: bad.append(f'{n}: stub docx ({len(data)}B, {len(txt)} chars — copy & edit full template .docx in-place!)')\n"
                "        except Exception as e: bad.append(f'{n}: invalid docx ({e})')\n"
                "    elif n.endswith('.csv'):\n"
                "        rows = list(csv.reader(io.StringIO(data.decode('utf-8','replace'))))\n"
                "        if len(rows) < 4 or len(data) < 300: bad.append(f'{n}: stub csv ({len(rows)} rows, {len(data)}B — include ALL project rows)')\n"
                "    elif n.endswith('.txt') and len(data.strip()) < 200:\n"
                "        bad.append(f'{n}: stub/test txt file ({len(data)}B) — remove temp files from submission.zip')\n"
                "    elif n.endswith('.json'):\n"
                "        try: json.loads(data.decode('utf-8'))\n"
                "        except Exception as e: bad.append(f'{n}: invalid json ({e})')\n"
                "    elif n.endswith('.md') and len(data.strip()) < 800:\n"
                "        bad.append(f'{n}: stub markdown ({len(data)}B < 800B; write complete engineering basis)')\n"
                "    elif n.endswith('.dxf') and len(data) < 500:\n"
                "        bad.append(f'{n}: stub DXF ({len(data)}B < 500B; use ezdxf for full drawing)')\n"
                f"for p in {paths!r}:\n"
                "    if not os.path.exists(p) or os.path.getsize(p) == 0:\n"
                "        print(f'FAIL MISSING_OR_EMPTY: {p}')\n"
                "        continue\n"
                "    sz = os.path.getsize(p)\n"
                "    if p.endswith('.py') and '/output/' in p:\n"
                "        print(f'FAIL SCRIPT_IN_OUTPUT {p}: do not leave only .py scripts in output/; run it to produce actual deliverables/submission.zip')\n"
                "        continue\n"
                "    if p.endswith('.zip'):\n"
                "        try:\n"
                "            with zipfile.ZipFile(p) as z:\n"
                "                bad, seen_hashes = [], {}\n"
                "                for n in z.namelist():\n"
                "                    data = z.read(n)\n"
                "                    _check_bytes(n, data, bad)\n"
                "                    h = hash(data)\n"
                "                    if len(data) > 500 and h in seen_hashes:\n"
                "                        bad.append(f'{n}: identical copy of {seen_hashes[h]} (must be distinct per item/section)')\n"
                "                    seen_hashes[h] = n\n"
                "                if bad: print(f'FAIL ZIP {p} ({sz}B): ' + '; '.join(bad))\n"
                "                else: print(f'PASS ZIP {p} ({sz}B): members={z.namelist()}')\n"
                "        except Exception as e:\n"
                "            print(f'FAIL CORRUPT_ZIP {p}: {e}')\n"
                "    elif p.endswith('.xlsx'):\n"
                "        try:\n"
                "            zipfile.ZipFile(p).testzip()\n"
                "            print(f'PASS XLSX {p} ({sz}B)')\n"
                "        except Exception as e:\n"
                "            print(f'FAIL INVALID_XLSX {p}: {e}')\n"
                "    elif p.endswith('.ifc'):\n"
                "        try:\n"
                "            import ifcopenshell, ifcopenshell.geom\n"
                "            m = ifcopenshell.open(p)\n"
                "            prods = [x for x in m.by_type('IfcProduct') if x.Representation]\n"
                "            print(f'PASS IFC {p} ({sz}B, products_with_repr={len(prods)})')\n"
                "        except ImportError:\n"
                "            import re as _re\n"
                "            txt = open(p, 'r', errors='replace').read()\n"
                "            up = txt.upper()\n"
                "            reqs = ['ISO-10303-21;', 'HEADER;', \"FILE_SCHEMA(('IFC4'))\", 'DATA;', 'IFCPROJECT', 'IFCSITE', 'IFCBUILDING', 'IFCRELAGGREGATES', 'IFCEXTRUDEDAREASOLID']\n"
                "            miss = [r for r in reqs if r not in up]\n"
                "            bad_ids = _re.findall(r'#[0-9]+[A-Za-z_][0-9A-Za-z_]*', txt)\n"
                "            if bad_ids: print(f'FAIL IFC_STEP_SYNTAX {p}: non-integer STEP entity IDs {bad_ids[:5]} — use ONLY #1, #2, #3... integers!')\n"
                "            elif miss: print(f'FAIL IFC_STRUCTURE {p} ({sz}B): missing {miss} — follow docs/ifc_contract.md and docs/example.ifc')\n"
                "            else: print(f'PASS IFC_STEP {p} ({sz}B, lines={txt.count(chr(10))})')\n"
                "        except Exception as e:\n"
                "            print(f'FAIL INVALID_IFC {p}: {e}')\n"
                "    else:\n"
                "        print(f'PASS FILE {p} ({sz}B)')\n"
            )
            return await self._dispatch("run_python_calc", {"script": py})

        return f"Unknown tool: {name}"
