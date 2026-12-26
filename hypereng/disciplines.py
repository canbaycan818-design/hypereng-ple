# Copyright 2026 HyperEng-PLE Authors
# Licensed under the Apache License, Version 2.0

"""Discipline classification & domain-specific physical-engineering checklists (Capabilities 1-8)."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Literal

Discipline = Literal["structural", "civil", "electrical", "mechanical", "multidisciplinary"]


@dataclass(frozen=True)
class DisciplineProfile:
    name: Discipline
    standards: tuple[str, ...]
    required_checks: tuple[str, ...]
    python_libs: tuple[str, ...]


PROFILES: dict[Discipline, DisciplineProfile] = {
    "structural": DisciplineProfile(
        name="structural",
        standards=("ASCE 7-22", "ACI 318-19", "AISC 360", "IBC"),
        required_checks=(
            "Verify load combinations (LRFD & ASD) and seismic/wind diaphragm shear distribution.",
            "Cross-check unit conversions between kips, klf, ksi, psf and kN, kPa, MPa.",
            "Validate chord/collector forces, aspect ratios, and drift limits before writing deliverable.",
        ),
        python_libs=("numpy", "scipy", "sympy"),
    ),
    "civil": DisciplineProfile(
        name="civil",
        standards=("ASTM D1557", "USACE", "HEC-RAS / Manning", "AASHTO"),
        required_checks=(
            "Verify consolidation/settlement equations, bearing capacity, and factor of safety (FS >= 1.5/3.0).",
            "Check compaction acceptance criteria (dry density, moisture tolerance, Proctor %).",
            "Verify hydrologic/hydraulic peak flows, spillway freeboard, and grading elevations.",
        ),
        python_libs=("numpy", "scipy", "pandas"),
    ),
    "electrical": DisciplineProfile(
        name="electrical",
        standards=("NFPA 70 (NEC)", "IEEE 1547", "IEC 60364", "IEEE 519"),
        required_checks=(
            "Verify ampacity derating (ambient temp, conduit fill), voltage drop (<3% branch / <5% total), and short-circuit fault current.",
            "Confirm MV/LV transformer sizing, backfeed/energization sequence, and protective relay coordination.",
            "Validate device takeoff counts, feeder schedules, and Division 26 specification compliance.",
        ),
        python_libs=("numpy", "pandas", "openpyxl"),
    ),
    "mechanical": DisciplineProfile(
        name="mechanical",
        standards=("ASHRAE 90.1 / 62.1", "NFPA 13 / 72", "ASME", "NIST LCC"),
        required_checks=(
            "Verify mass/energy balance, heat rejection (tons / kW / GPM / delta-T), and pump head/NPSH.",
            "Validate 25-year Life-Cycle Cost (NPV, discount rate, escalation, O&M) using Python.",
            "Check LES mesh convergence, Courant/y+ bounds, and fire/smoke convergence residuals.",
        ),
        python_libs=("numpy", "scipy", "pandas"),
    ),
    "multidisciplinary": DisciplineProfile(
        name="multidisciplinary",
        standards=("IBC", "ASCE 7", "NEC", "ASHRAE"),
        required_checks=(
            "Cross-check all 3D CAD/IFC4 clashes, offsets, and site elevations.",
            "Verify every deliverable path, unit system, and calculation table in Python.",
        ),
        python_libs=("numpy", "scipy", "pandas", "ezdxf"),
    ),
}

_KEYWORDS: dict[Discipline, tuple[str, ...]] = {
    "structural": (
        "seismic", "diaphragm", "shear", "wind", "roof-deck", "roof deck",
        "frame", "shoring", "footing", "foundation", "structural", "moment", "beam", "column",
    ),
    "civil": (
        "settlement", "compaction", "fill", "spillway", "landscape", "grading",
        "soil", "clay", "geotech", "drainage", "excavation", "proctor", "culvert",
    ),
    "electrical": (
        "cable", "lv-", "mv-", "energization", "backfeed", "solar", "pto",
        "permission to operate", "division 26", "division-26", "device takeoff",
        "ampacity", "voltage", "breaker", "substation", "feeder", "capacity",
    ),
    "mechanical": (
        "cooling", "heat-rejection", "heat rejection", "life-cycle", "hvac",
        "fire", "les", "mesh", "mep", "chiller", "flush", "pump", "cfm", "btu",
    ),
}


def classify_discipline(instruction: str) -> DisciplineProfile:
    """Classify task into its primary physical-engineering discipline."""
    text = instruction.lower()
    scores: dict[Discipline, int] = {k: 0 for k in _KEYWORDS}
    for disc, kws in _KEYWORDS.items():
        for kw in kws:
            if re.search(rf"\b{re.escape(kw)}", text) or kw in text:
                scores[disc] += 1
    best_disc = max(scores, key=lambda d: scores[d])
    if scores[best_disc] == 0:
        return PROFILES["multidisciplinary"]
    return PROFILES[best_disc]


def build_discipline_guidance(profile: DisciplineProfile) -> str:
    """Render concise discipline-specific engineering checklist for the agent."""
    checks = "\n".join(f"- {c}" for c in profile.required_checks)
    return (
        f"[DISCIPLINE PROFILE: {profile.name.upper()}]\n"
        f"Applicable Standards: {', '.join(profile.standards)}\n"
        f"Preferred Python Verification Libraries: {', '.join(profile.python_libs)}\n"
        f"Mandatory Engineering Checks:\n{checks}\n"
        "Rubric & Zero-Fail Gate (G=1): Address EVERY sub-question explicitly with unit-verified Python outputs, "
        "cite exact governing code clauses, include a structured summary table in final deliverables, "
        "and run `verify_deliverables` after every deliverable mutation."
    )
