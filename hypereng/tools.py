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
    {
        "type": "function",
        "function": {
            "name": "view_image",
            "description": "Visually inspect a PNG/JPG engineering drawing or image file inside the task container.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to .png or .jpg file"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "crop_image",
            "description": "Zoom 4x into a normalized sub-region (x0,y0,x1,y1 in 0..1) of a PNG/JPG drawing to read small table text, callouts, and dimensions clearly.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to .png or .jpg file"},
                    "x0": {"type": "number", "description": "Left fraction 0.0..1.0"},
                    "y0": {"type": "number", "description": "Top fraction 0.0..1.0"},
                    "x1": {"type": "number", "description": "Right fraction 0.0..1.0"},
                    "y1": {"type": "number", "description": "Bottom fraction 0.0..1.0"},
                },
                "required": ["path", "x0", "y0", "x1", "y1"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "scan_drawing_grid",
            "description": "Split a high-resolution PNG/JPG/PDF engineering drawing (if PDF, specify 1-based page) into an overlapping rows x cols grid and run upscaled OCR across every tile to extract ALL callouts, inlet types, keyed notes, and equipment tags.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to .png, .jpg, or .pdf drawing"},
                    "page": {"type": "integer", "default": 1, "description": "1-based page number if path is .pdf"},
                    "rows": {"type": "integer", "default": 3},
                    "cols": {"type": "integer", "default": 3},
                },
                "required": ["path"],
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

        compacted = res if name == "view_image" else compact_output(res)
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
                "        try:\n"
                "            with zipfile.ZipFile(io.BytesIO(data)) as xz:\n"
                "                xz.testzip()\n"
                "                sheets = [s for s in xz.namelist() if s.startswith('xl/worksheets/sheet') and s.endswith('.xml')]\n"
                "                tot_rows = sum(xz.read(s).count(b'<row ') + xz.read(s).count(b'<row>') for s in sheets)\n"
                "                if 'constraint' in n.lower() and tot_rows < 12:\n"
                "                    bad.append(f'{n}: stub constraint register ({tot_rows} rows — populate ALL constraint families!)')\n"
                "                elif tot_rows < max(4, len(sheets) * 2):\n"
                "                    bad.append(f'{n}: stub xlsx ({tot_rows} rows across {len(sheets)} sheets — populate all rows!)')\n"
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
                f"_paths = list({paths!r})\n"
                "for _pp in list(_paths):\n"
                "    if _pp.endswith('.ifc'):\n"
                "        _cand = os.path.join(os.path.dirname(_pp) or '.', 'solution.py')\n"
                "        if os.path.exists(_cand) and _cand not in _paths: _paths.append(_cand)\n"
                "for p in _paths:\n"
                "    if not os.path.exists(p) or os.path.getsize(p) == 0:\n"
                "        print(f'FAIL MISSING_OR_EMPTY: {p}')\n"
                "        continue\n"
                "    sz = os.path.getsize(p)\n"
                "    if p.endswith('.py') and ('/output/' in p or p.startswith('output/')):\n"
                "        if os.path.basename(p) == 'solution.py':\n"
                "            try:\n"
                "                import ast as _ast; _src = open(p, 'r', errors='replace').read(); _ast.parse(_src)\n"
                "                _errs = []\n"
                "                if 'ifcopenshell' in _src:\n"
                "                    import subprocess as _sp, ifcopenshell as _ifc, ifcopenshell.geom as _geom\n"
                "                    _tmp_ifc = '/tmp/_verify_sol.ifc'\n"
                "                    _r = _sp.run(['python3', p, _tmp_ifc], capture_output=True, text=True, timeout=60)\n"
                "                    if _r.returncode != 0 or not os.path.exists(_tmp_ifc):\n"
                "                        _errs.append(f'execution failed rc={_r.returncode}: {_r.stderr[-300:]}')\n"
                "                    else:\n"
                "                        _m = _ifc.open(_tmp_ifc)\n"
                "                        _projs = _m.by_type('IfcProject')\n"
                "                        if not _projs or not _projs[0].UnitsInContext or not _projs[0].RepresentationContexts:\n"
                "                            _errs.append('IfcProject missing UnitsInContext or RepresentationContexts')\n"
                "                        _absp = os.path.abspath(p).lower()\n"
                "                        _is_dc = ('Pset_DCM_' in _src or 'mep_routing' in _absp or 'dc_model' in _absp or 'hall_seed' in _absp or 'IfcFurniture' in _src or 'IfcPipeSegment' in _src or len(_m.by_type('IfcProduct')) >= 50)\n"
                "                        if _is_dc:\n"
                "                            try:\n"
                "                                import ifcopenshell.validate as _ifcval\n"
                "                                _jl = _ifcval.json_logger(); _ifcval.validate(_m, _jl, express_rules=True)\n"
                "                                if _jl.statements: _errs.append(f'EXPRESS_RULES: {len(_jl.statements)} errors, e.g. {_jl.statements[0]}')\n"
                "                            except Exception: pass\n"
                "                            if len(_m.by_type('IfcFurniture')) < 20:\n"
                "                                _errs.append(f'STUB_RACKS: got {len(_m.by_type(\"IfcFurniture\"))} IfcFurniture racks, need ALL racks from A-101/A-601 drawings (use view_image!)')\n"
                "                            if len(_m.by_type('IfcPropertySet')) < 20 or 'Pset_DCM_' not in _src:\n"
                "                                _errs.append(f'MISSING_PSETS: Pset_DCM_* IfcPropertySet required on ALL racks/equipment/segments (got {len(_m.by_type(\"IfcPropertySet\"))})')\n"
                "                            if len(_m.by_type('IfcSystem')) < 3 or not _m.by_type('IfcRelAssignsToGroup'):\n"
                "                                _errs.append(f'MISSING_IFCSYSTEM: need >=3 IfcSystems (telecom, power, CHW) + IfcRelAssignsToGroup (got {len(_m.by_type(\"IfcSystem\"))})')\n"
                "                            _eq = len(_m.by_type('IfcFlowTerminal')) + len(_m.by_type('IfcUnitaryEquipment')) + len(_m.by_type('IfcElectricDistributionBoard'))\n"
                "                            if _eq < 8:\n"
                "                                _errs.append(f'MISSING_EQUIPMENT: CRAHs/PDUs/sprinklers missing (got {_eq}, need >=8)')\n"
                "                            _spr = len(_m.by_type('IfcFireSuppressionTerminal')) + len([_t for _t in _m.by_type('IfcFlowTerminal') + _m.by_type('IfcFlowController') if 'sprink' in ((_t.Name or '') + ' ' + (getattr(_t, 'ObjectType', '') or '')).lower()])\n"
                "                            if _spr < 10:\n"
                "                                _errs.append(f'MISSING_SPRINKLERS: need ALL sprinkler heads from F-101 drawing (got {_spr}, need >=10)')\n"
                "                            _mep = len(_m.by_type('IfcCableCarrierSegment')) + len(_m.by_type('IfcPipeSegment')) + len(_m.by_type('IfcFlowSegment'))\n"
                "                            if _mep < 12:\n"
                "                                _errs.append(f'STUB_MEP_SEGMENTS: need backbone + row branches for all 3 services (got {_mep} segments, need >=12)')\n"
                "                        _si = [u for u in _m.by_type('IfcSIUnit') if u.UnitType == 'LENGTHUNIT']\n"
                "                        _is_m = any(getattr(u, 'Prefix', None) is None and getattr(u, 'Name', '') == 'METRE' for u in _si)\n"
                "                        _s = _geom.settings()\n"
                "                        _xs, _ys, _zs, _boxes, _bx_map = [], [], [], [], {}\n"
                "                        for _pr in _m.by_type('IfcProduct'):\n"
                "                            if not _pr.Representation: continue\n"
                "                            try:\n"
                "                                _sh = _geom.create_shape(_s, _pr)\n"
                "                                _v = _sh.geometry.verts\n"
                "                                _px, _py, _pz = _v[0::3], _v[1::3], _v[2::3]\n"
                "                                if not _px: continue\n"
                "                                _bx = (min(_px), max(_px), min(_py), max(_py), min(_pz), max(_pz))\n"
                "                                if len(_xs) < 25000:\n"
                "                                    _xs.extend(_px); _ys.extend(_py); _zs.extend(_pz)\n"
                "                                if not _pr.is_a('IfcSlab') and 'floor' not in (_pr.Name or '').lower():\n"
                "                                    _boxes.append((_pr.Name or _pr.is_a(), _bx))\n"
                "                                    _bx_map[_pr.GlobalId] = _bx\n"
                "                            except Exception: pass\n"
                "                        if _xs and _is_m and (max(_xs) - min(_xs) > 500 or max(_ys) - min(_ys) > 500):\n"
                "                            _errs.append(f'SCALE_ERROR: LENGTHUNIT=METRE but extent is {max(_xs)-min(_xs):.1f}m x {max(_ys)-min(_ys):.1f}m (mixed mm dimensions with METRE!)')\n"
                "                        if _is_dc and _zs and (max(_zs) - min(_zs) < 1.5):\n"
                "                            _errs.append(f'Z_SCALE_ERROR: hall height is only {max(_zs)-min(_zs):.3f}m (do NOT divide Z by 1000 when IfcSIUnit is MILLI METRE!)')\n"
                "                        if _is_dc and _zs and (max(_zs) > 5.5 or max(_xs) > 45.0 or max(_ys) > 45.0):\n"
                "                            _errs.append(f'DOUBLE_PLACEMENT_OFFSET: model extent X={max(_xs):.1f}m, Y={max(_ys):.1f}m, Z={max(_zs):.1f}m exceeds hall (~27x21x3.6m) — do NOT apply x,y,z in BOTH ObjectPlacement AND ProfileDef/Solid!')\n"
                "                        if _is_dc:\n"
                "                            _sys_map = {}\n"
                "                            for _rel in _m.by_type('IfcRelAssignsToGroup'):\n"
                "                                _grp = _rel.RelatingGroup\n"
                "                                if not _grp or not _grp.is_a('IfcSystem'): continue\n"
                "                                _ent = _sys_map.setdefault(_grp.GlobalId, [_grp.Name or 'Sys', []])\n"
                "                                for _o in (_rel.RelatedObjects or []):\n"
                "                                    if _o.is_a('IfcElectricDistributionBoard') and ('busway' in ((_o.Name or '') + ' ' + (getattr(_o, 'ObjectType', '') or '')).lower()):\n"
                "                                        _errs.append(f'WRONG_ENTITY_CLASS: {_o.Name} must be IfcCableCarrierSegment/IfcFlowSegment, NOT IfcElectricDistributionBoard')\n"
                "                                    if _o.GlobalId in _bx_map and (_o.is_a('IfcDistributionFlowElement') or _o.is_a('IfcFlowSegment') or _o.is_a('IfcCableCarrierSegment') or _o.is_a('IfcPipeSegment') or _o.is_a('IfcCableSegment')):\n"
                "                                        _ent[1].append((_o, _bx_map[_o.GlobalId]))\n"
                "                            _trays, _bws = [], []\n"
                "                            _spr_zs = [_bx_map[t.GlobalId][4] for t in (_m.by_type('IfcFireSuppressionTerminal') + _m.by_type('IfcFlowTerminal') + _m.by_type('IfcFlowController')) if t.GlobalId in _bx_map and 'sprink' in ((t.Name or '') + ' ' + (getattr(t, 'ObjectType', '') or '')).lower()]\n"
                "                            _spr_lim = (min(_spr_zs) - 0.45) if _spr_zs else None\n"
                "                            _rboxes = [_bx_map[r.GlobalId] for r in _m.by_type('IfcFurniture') if r.GlobalId in _bx_map]\n"
                "                            _row_spans = []\n"
                "                            for _rb in sorted(_rboxes, key=lambda b: b[2]):\n"
                "                                _ym = (_rb[2] + _rb[3]) * 0.5\n"
                "                                if _row_spans and abs(_row_spans[-1][0] - _ym) < 1.0:\n"
                "                                    _rs = _row_spans[-1]; _rs[1] = min(_rs[1], _rb[0]); _rs[2] = max(_rs[2], _rb[1])\n"
                "                                else:\n"
                "                                    _row_spans.append([_ym, _rb[0], _rb[1]])\n"
                "                            for _gname, _pairs in _sys_map.values():\n"
                "                                _sboxes = [_bx for _, _bx in _pairs]\n"
                "                                for _o, _bx in _pairs:\n"
                "                                    _zb = _bx[4]\n"
                "                                    if 0.5 < _zb < 2.59:\n"
                "                                        _errs.append(f'HEADROOM_VIOLATION: {_o.Name} bottom Z={_zb:.2f}m < 2.60m'); break\n"
                "                                    if _spr_lim is not None and _bx[5] > _spr_lim:\n"
                "                                        _errs.append(f'SPRINKLER_CLEARANCE_FAIL: {_o.Name} top Z={_bx[5]:.2f}m > sprinkler-460mm limit {_spr_lim:.2f}m'); break\n"
                "                                    _nm = ((_o.Name or '') + ' ' + (getattr(_o, 'ObjectType', '') or '')).lower()\n"
                "                                    if 'tray' in _nm or 'ct' in _nm or _o.is_a('IfcCableCarrierSegment'): _trays.append((_o.Name, _bx))\n"
                "                                    elif 'busway' in _nm or 'bw' in _nm: _bws.append((_o.Name, _bx))\n"
                "                                if len(_sboxes) < 4 or (sum(max(_b[1]-_b[0], _b[3]-_b[2]) for _b in _sboxes) < 35.0):\n"
                "                                    _errs.append(f'STUB_SYSTEM_SEGMENTS: {_gname} insufficient routing ({len(_sboxes)} segs; must route backbone + full >=80% row branches for ALL rows & CRAHs!)')\n"
                "                                for _ry, _rx0, _rx1 in _row_spans:\n"
                "                                    _rlen = max(_rx1 - _rx0, 0.1)\n"
                "                                    _near = [b for b in _sboxes if b[2] - 2.5 <= _ry <= b[3] + 2.5]\n"
                "                                    _cov = sum(max(0.0, min(b[1], _rx1) - max(b[0], _rx0)) for b in _near)\n"
                "                                    if _cov < 0.8 * _rlen:\n"
                "                                        _errs.append(f'ROW_COVERAGE_FAIL: {_gname} only covers {_cov:.1f}/{_rlen:.1f}m (<80%) of rack row at Y={_ry:.1f}m'); break\n"
                "                                if len(_sboxes) >= 2:\n"
                "                                    _vis = {0}; _q = [0]\n"
                "                                    while _q:\n"
                "                                        _u = _q.pop(); _bu = _sboxes[_u]\n"
                "                                        for _v in range(len(_sboxes)):\n"
                "                                            if _v in _vis: continue\n"
                "                                            _bv = _sboxes[_v]\n"
                "                                            if _bu[1]+0.25 >= _bv[0] and _bv[1]+0.25 >= _bu[0] and _bu[3]+0.25 >= _bv[2] and _bv[3]+0.25 >= _bu[2] and _bu[5]+0.25 >= _bv[4] and _bv[5]+0.25 >= _bu[4]:\n"
                "                                                _vis.add(_v); _q.append(_v)\n"
                "                                    if len(_vis) < len(_sboxes):\n"
                "                                        _errs.append(f'DISCONNECTED_SYSTEM: {_gname} only connected {len(_vis)}/{len(_sboxes)} segments (add perpendicular headers!)')\n"
                "                            for _tn, _tb in _trays:\n"
                "                                for _bn, _bb in _bws:\n"
                "                                    _dx = max(_tb[0]-_bb[1], _bb[0]-_tb[1], 0.0)\n"
                "                                    _dy = max(_tb[2]-_bb[3], _bb[2]-_tb[3], 0.0)\n"
                "                                    _dz = max(_tb[4]-_bb[5], _bb[4]-_tb[5], 0.0)\n"
                "                                    if max(_dx, _dy, _dz) < 0.295:\n"
                "                                        _errs.append(f'SEPARATION_VIOLATION: {_tn} vs {_bn} gap < 300mm on all axes (dx={_dx:.2f}, dy={_dy:.2f}, dz={_dz:.2f}m — shift Y or Z by >=0.35m)'); break\n"
                "                                else: continue\n"
                "                                break\n"
                "                            _chw_boxes = [_bx for _gn, _ps in _sys_map.values() if ('chw' in _gn.lower() or 'water' in _gn.lower()) for _, _bx in _ps]\n"
                "                            for _cr in (_m.by_type('IfcUnitaryEquipment') + _m.by_type('IfcEnergyConversionDevice') + _m.by_type('IfcFlowStorageDevice')):\n"
                "                                if _cr.GlobalId in _bx_map and 'crah' in ((_cr.Name or '') + ' ' + (getattr(_cr, 'ObjectType', '') or '')).lower():\n"
                "                                    _cb = _bx_map[_cr.GlobalId]\n"
                "                                    if _chw_boxes and not any(max(_cb[0]-_wb[1], _wb[0]-_cb[1], 0.0)**2 + max(_cb[2]-_wb[3], _wb[2]-_cb[3], 0.0)**2 <= 2.5**2 for _wb in _chw_boxes):\n"
                "                                        _errs.append(f'CRAH_COVERAGE_FAIL: {_cr.Name} at X={_cb[0]:.1f}m, Y={_cb[2]:.1f}m has no CHW pipe within 2.5m'); break\n"
                "                            for _pd in _m.by_type('IfcElectricDistributionBoard'):\n"
                "                                if _pd.GlobalId in _bx_map and 'pdu' in ((_pd.Name or '') + ' ' + (getattr(_pd, 'ObjectType', '') or '')).lower():\n"
                "                                    _pb = _bx_map[_pd.GlobalId]\n"
                "                                    for _wb in _chw_boxes:\n"
                "                                        if _wb[1] > _pb[0] and _pb[1] > _wb[0] and _wb[3] > _pb[2] and _pb[3] > _wb[2] and _wb[5] > _pb[5] and _wb[4] < _pb[5] + 1.80:\n"
                "                                            _errs.append(f'PDU_DEDICATED_SPACE_FAIL: CHW pipe inside 1.80m zone above {_pd.Name} (move CHW away in X/Y)'); break\n"
                "                        _tol = 0.002\n"
                "                        _clashes = []\n"
                "                        for _i in range(len(_boxes)):\n"
                "                            _n1, _b1 = _boxes[_i]\n"
                "                            for _j in range(_i + 1, len(_boxes)):\n"
                "                                _n2, _b2 = _boxes[_j]\n"
                "                                if _b1[1]-_b2[0] > _tol and _b2[1]-_b1[0] > _tol and _b1[3]-_b2[2] > _tol and _b2[3]-_b1[2] > _tol and _b1[5]-_b2[4] > _tol and _b2[5]-_b1[4] > _tol:\n"
                "                                    _clashes.append(f'{_n1} (Z={_b1[4]:.2f}..{_b1[5]:.2f}m) vs {_n2} (Z={_b2[4]:.2f}..{_b2[5]:.2f}m)')\n"
                "                                    if len(_clashes) >= 5: break\n"
                "                            if len(_clashes) >= 5: break\n"
                "                        if _clashes:\n"
                "                            _errs.append('3D_CLASHES: ' + '; '.join(_clashes))\n"
                "                        try: os.remove(_tmp_ifc)\n"
                "                        except Exception: pass\n"
                "                if _errs: print(f'FAIL SOLUTION_PY {p}: ' + '; '.join(_errs))\n"
                "                else: print(f'PASS SOLUTION_PY {p} ({sz}B)')\n"
                "            except Exception as e:\n"
                "                print(f'FAIL SOLUTION_PY_SYNTAX {p}: {e}')\n"
                "        else:\n"
                "            print(f'FAIL SCRIPT_IN_OUTPUT {p}: do not leave helper .py scripts in output/ (keep solution.py if task requires it)')\n"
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
                "            with zipfile.ZipFile(p) as xz:\n"
                "                xz.testzip()\n"
                "                sheets = [s for s in xz.namelist() if s.startswith('xl/worksheets/sheet') and s.endswith('.xml')]\n"
                "                tot_rows = sum(xz.read(s).count(b'<row ') + xz.read(s).count(b'<row>') for s in sheets)\n"
                "                import xml.etree.ElementTree as _ET, glob as _glob\n"
                "                _wb_xml = _ET.fromstring(xz.read('xl/workbook.xml'))\n"
                "                _out_sheets = [e.attrib.get('name', '') for e in _wb_xml.iter() if e.tag.endswith('sheet')]\n"
                "                _tpl_mismatch = []\n"
                "                for _tp in _glob.glob('/filesystem/**/templates/*.xlsx', recursive=True):\n"
                "                    _tbase = os.path.basename(_tp).lower().replace('_template', '').replace('-template', '').replace('.xlsx', '')\n"
                "                    _pbase = os.path.basename(p).lower().replace('.xlsx', '')\n"
                "                    if _tbase and (_tbase in _pbase or _pbase in _tbase):\n"
                "                        with zipfile.ZipFile(_tp) as tz:\n"
                "                            _twb = _ET.fromstring(tz.read('xl/workbook.xml'))\n"
                "                            _tsheets = [e.attrib.get('name', '') for e in _twb.iter() if e.tag.endswith('sheet')]\n"
                "                            _miss_s = [s for s in _tsheets if s not in _out_sheets]\n"
                "                            if _miss_s:\n"
                "                                _tpl_mismatch.append(f'missing template sheets {_miss_s} from {_tp} (found {_out_sheets})')\n"
                "                if _tpl_mismatch:\n"
                "                    print(f'FAIL TEMPLATE_MISMATCH {p}: ' + '; '.join(_tpl_mismatch))\n"
                "                elif tot_rows < max(4, len(sheets) * 2):\n"
                "                    print(f'FAIL STUB_XLSX {p} ({sz}B): only {tot_rows} rows across {len(sheets)} sheets — populate all rows!')\n"
                "                else:\n"
                "                    print(f'PASS XLSX {p} ({sz}B, sheets={len(sheets)}, rows={tot_rows})')\n"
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
                "    elif p.endswith('.csv'):\n"
                "        try:\n"
                "            _lines = [ln for ln in open(p, 'r', errors='replace').read().splitlines() if ln.strip()]\n"
                "            _txt = '\\n'.join(_lines)\n"
                "            _takeoff_p = os.path.join(os.path.dirname(p), 'takeoff.csv')\n"
                "            _bom_min = 20 if (os.path.basename(p).lower() == 'bom.csv' and os.path.exists(_takeoff_p) and len(open(_takeoff_p, errors='replace').read().splitlines()) >= 8) else 2\n"
                "            if len(_lines) < _bom_min:\n"
                "                print(f'FAIL STUB_CSV {p}: only {len(_lines)} row(s) (need >= {_bom_min}) — include ALL project rows/materials!')\n"
                "            elif any(tok in _txt for tok in ('TODO', 'TBD', '[INSERT', 'PLACEHOLDER')):\n"
                "                print(f'FAIL PLACEHOLDER_CSV {p}: contains TODO/TBD/PLACEHOLDER!')\n"
                "            else:\n"
                "                print(f'PASS CSV {p} ({sz}B, rows={len(_lines)})')\n"
                "        except Exception as e:\n"
                "            print(f'FAIL INVALID_CSV {p}: {e}')\n"
                "    elif p.endswith('.docx'):\n"
                "        try:\n"
                "            import xml.etree.ElementTree as _ET\n"
                "            with zipfile.ZipFile(p) as dx:\n"
                "                dx.testzip()\n"
                "                _dtxt = ''.join(_ET.fromstring(dx.read('word/document.xml')).itertext())\n"
                "                if len(_dtxt.strip()) < 300:\n"
                "                    print(f'FAIL STUB_DOCX {p}: only {len(_dtxt.strip())} chars of body text!')\n"
                "                elif any(tok in _dtxt for tok in ('TODO', 'TBD', '[INSERT', 'PLACEHOLDER')):\n"
                "                    print(f'FAIL PLACEHOLDER_DOCX {p}: contains TODO/TBD/PLACEHOLDER!')\n"
                "                else:\n"
                "                    print(f'PASS DOCX {p} ({sz}B, chars={len(_dtxt.strip())})')\n"
                "        except Exception as e:\n"
                "            print(f'FAIL INVALID_DOCX {p}: {e}')\n"
                "    elif p.endswith('.dxf'):\n"
                "        _dxf_txt = open(p, 'r', errors='replace').read()\n"
                "        if sz < 1000 or 'ENTITIES' not in _dxf_txt:\n"
                "            print(f'FAIL STUB_DXF {p} ({sz}B): missing ENTITIES or <1KB!')\n"
                "        else:\n"
                "            print(f'PASS DXF {p} ({sz}B)')\n"
                "    elif p.endswith('.md'):\n"
                "        _md_txt = open(p, 'r', errors='replace').read()\n"
                "        if len(_md_txt.strip()) < 200:\n"
                "            print(f'FAIL STUB_MD {p}: only {len(_md_txt.strip())} chars!')\n"
                "        elif any(tok in _md_txt for tok in ('TODO', 'TBD', '[INSERT', 'PLACEHOLDER')):\n"
                "            print(f'FAIL PLACEHOLDER_MD {p}: contains TODO/TBD/PLACEHOLDER!')\n"
                "        else:\n"
                "            print(f'PASS MD {p} ({sz}B, chars={len(_md_txt.strip())})')\n"
                "    else:\n"
                "        print(f'PASS FILE {p} ({sz}B)')\n"
            )
            return await self._dispatch("run_python_calc", {"script": py})

        if name == "view_image":
            path = str(args.get("path", ""))
            py = (
                "import base64, mimetypes, os\n"
                f"p = {path!r}\n"
                "if not os.path.exists(p):\n"
                "    print(f'ERROR: image not found: {p}')\n"
                "else:\n"
                "    mime = mimetypes.guess_type(p)[0] or 'image/png'\n"
                "    raw = open(p, 'rb').read()\n"
                "    b64 = base64.b64encode(raw).decode('ascii')\n"
                "    if len(b64) <= 15000:\n"
                "        print(f'__IMAGE_DATA_URL__:{mime}:{p}\\ndata:{mime};base64,{b64}')\n"
                "    else:\n"
                "        open('/tmp/_hypereng_img.b64', 'w').write(b64)\n"
                "        print(f'__IMAGE_CHUNKED__:{mime}:{p}:{len(b64)}')\n"
            )
            return await self._dispatch("run_python_calc", {"script": py})

        if name == "crop_image":
            path = str(args.get("path", ""))
            x0 = float(args.get("x0", 0.0))
            y0 = float(args.get("y0", 0.0))
            x1 = float(args.get("x1", 1.0))
            y1 = float(args.get("y1", 1.0))
            if max(x0, y0, x1, y1) > 1.0:
                x0, y0, x1, y1 = x0 / 100.0, y0 / 100.0, x1 / 100.0, y1 / 100.0
            x0, y0 = max(0.0, min(0.95, x0)), max(0.0, min(0.95, y0))
            x1, y1 = max(x0 + 0.05, min(1.0, x1)), max(y0 + 0.05, min(1.0, y1))
            py = (
                "import base64, io, os\n"
                f"p = {path!r}\n"
                "if not os.path.exists(p):\n"
                "    print(f'ERROR: image not found: {p}')\n"
                "else:\n"
                "    from PIL import Image\n"
                "    im = Image.open(p)\n"
                "    w, h = im.size\n"
                f"    box = (int({x0}*w), int({y0}*h), int({x1}*w), int({y1}*h))\n"
                "    cr = im.crop(box)\n"
                "    if cr.width < 1200 and cr.height < 1200:\n"
                "        cr = cr.resize((cr.width * 2, cr.height * 2), Image.Resampling.LANCZOS)\n"
                "    buf = io.BytesIO(); cr.save(buf, format='PNG')\n"
                "    b64 = base64.b64encode(buf.getvalue()).decode('ascii')\n"
                f"    lbl = f'{{p}}[{{box[0]}}:{{box[2]}},{{box[1]}}:{{box[3]}}]' \n"
                "    if len(b64) <= 15000:\n"
                "        print(f'__IMAGE_DATA_URL__:image/png:{lbl}\\ndata:image/png;base64,{b64}')\n"
                "    else:\n"
                "        open('/tmp/_hypereng_img.b64', 'w').write(b64)\n"
                "        print(f'__IMAGE_CHUNKED__:image/png:{lbl}:{len(b64)}')\n"
            )
            return await self._dispatch("run_python_calc", {"script": py})

        if name == "scan_drawing_grid":
            path = str(args.get("path", ""))
            page_num = max(1, int(args.get("page", 1)))
            rows = max(1, min(5, int(args.get("rows", 3))))
            cols = max(1, min(5, int(args.get("cols", 3))))
            py = (
                "import io, os\n"
                f"p = {path!r}\n"
                "if not os.path.exists(p):\n"
                "    print(f'ERROR: drawing not found: {p}')\n"
                "else:\n"
                "    from PIL import Image\n"
                "    import pytesseract\n"
                "    if p.lower().endswith('.pdf'):\n"
                "        import pymupdf\n"
                f"        doc = pymupdf.open(p); pg = doc[min(len(doc)-1, {page_num}-1)]\n"
                "        pix = pg.get_pixmap(dpi=200)\n"
                "        im = Image.open(io.BytesIO(pix.tobytes('png'))).convert('L')\n"
                "    else:\n"
                "        im = Image.open(p).convert('L')\n"
                "    w, h = im.size\n"
                f"    R, C = {rows}, {cols}\n"
                "    print(f'DRAWING {p}: {w}x{h}, grid={R}x{C}')\n"
                "    for r in range(R):\n"
                "        for c in range(C):\n"
                "            x0 = max(0, int((c / C - 0.04) * w)); x1 = min(w, int(((c + 1) / C + 0.04) * w))\n"
                "            y0 = max(0, int((r / R - 0.04) * h)); y1 = min(h, int(((r + 1) / R + 0.04) * h))\n"
                "            tile = im.crop((x0, y0, x1, y1))\n"
                "            if tile.width < 1400: tile = tile.resize((tile.width * 2, tile.height * 2), Image.Resampling.LANCZOS)\n"
                "            txt = ' | '.join(ln.strip() for ln in pytesseract.image_to_string(tile).splitlines() if ln.strip())\n"
                "            print(f'[TILE r={r} c={c} x={x0}..{x1} y={y0}..{y1}]: {txt[:1200]}')\n"
            )
            return await self._dispatch("run_python_calc", {"script": py})

        return f"Unknown tool: {name}"
