"""
linter.py — Zero-dependency static Ladder Diagram linter (OZ001-OZ005)
for extracted open-zap TIA Portal projects.
"""

from __future__ import annotations

import hashlib
import json
import ntpath
from pathlib import Path
from typing import Any

_INFO_URI = "https://github.com/siegzeon0079/open-zap"
_HELP_URI = f"{_INFO_URI}#static-plc-linter"

LINT_RULES: list[dict[str, str]] = [
    {
        "id": "OZ001",
        "name": "DuplicateCoilWrite",
        "shortDescription": "Duplicate standard Coil writing to the same tag.",
        "fullDescription": "Writing to the same tag from multiple standard Coil instructions causes last-rung-wins overwrites and unpredictable PLC output state.",
        "defaultLevel": "error",
        "helpUri": _HELP_URI,
    },
    {
        "id": "OZ002",
        "name": "SetResetImbalance",
        "shortDescription": "Set/Reset coil imbalance (SCoil without RCoil or vice versa).",
        "fullDescription": "A latched bit with only SCoil or only RCoil cannot be reliably cleared or set within the scanned LAD logic.",
        "defaultLevel": "warning",
        "helpUri": _HELP_URI,
    },
    {
        "id": "OZ003",
        "name": "UnguardedMotionCommand",
        "shortDescription": "Motion command Execute pin has no gating operand.",
        "fullDescription": "An MC_MOVE* or MC_HOME block with a missing or constant TRUE/1 Execute input can trigger unintended axis motion on PLC startup.",
        "defaultLevel": "warning",
        "helpUri": _HELP_URI,
    },
    {
        "id": "OZ004",
        "name": "DuplicateFbInstanceDb",
        "shortDescription": "Duplicate FB instance DB reused across multiple call sites.",
        "fullDescription": "Sharing a single instance DB across multiple FB calls corrupts internal state, edge triggers, and motion/timer status.",
        "defaultLevel": "warning",
        "helpUri": _HELP_URI,
    },
    {
        "id": "OZ005",
        "name": "UnresolvedSymbolicReference",
        "shortDescription": "Unresolved symbol reference (Ref#...) in operand.",
        "fullDescription": "An unresolved Ref# placeholder indicates a symbol reference that could not be mapped from IdentXmlPart metadata.",
        "defaultLevel": "note",
        "helpUri": _HELP_URI,
    },
]

_STD_COIL_NAMES = {"coil", "ncoil", "pcoil"}
_SET_COIL_NAMES = {"scoil", "setcoil"}
_RESET_COIL_NAMES = {"rcoil", "resetcoil"}
_MOTION_CALL_NAMES = {
    "mc_moveabsolute",
    "mc_moverelative",
    "mc_movevelocity",
    "mc_movejog",
    "mc_home",
}
_UNGUARDED_LITERALS = {"true", "1"}


def _coil_operand(el: dict[str, Any]) -> str:
    pins = el.get("pins") or {}
    for key in ("operand", "in", "bit", "Operand"):
        if pins.get(key):
            return str(pins[key]).strip()
    for val in pins.values():
        if val:
            return str(val).strip()
    return ""


def lint_project(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Run static PLC ladder rules OZ001-OZ005 on an extracted project dict."""
    findings: list[dict[str, Any]] = []

    std_coil_sites: dict[str, list[tuple[int | None, str | None]]] = {}
    set_coil_sites: dict[str, list[tuple[int | None, str | None]]] = {}
    reset_coil_sites: dict[str, list[tuple[int | None, str | None]]] = {}
    instance_sites: dict[str, list[tuple[int | None, str | None, str]]] = {}

    for nw in project.get("networks") or []:
        nw_idx = nw.get("index")
        nid = nw.get("nid")

        # Collect wired destination pins per element uid so ladder-wired Execute counts as guarded.
        wired_pins_by_uid: dict[str, set[str]] = {}
        for w in nw.get("wires") or []:
            for lnk in w.get("pcon_links") or []:
                dst_u = str(lnk.get("to_uid", ""))
                dst_p = str(lnk.get("to_pin") or "").strip().lower()
                if dst_u and dst_p:
                    wired_pins_by_uid.setdefault(dst_u, set()).add(dst_p)

        for el in nw.get("elements") or []:
            uid = str(el.get("uid", ""))
            kind = el.get("kind", "Part")
            name = (el.get("name") or "").strip()
            name_low = name.lower()
            pins = el.get("pins") or {}

            # Collect coil sites for OZ001 / OZ002
            if kind != "Call":
                op = _coil_operand(el)
                if op and not op.startswith("Ref#"):
                    if name_low in _STD_COIL_NAMES:
                        std_coil_sites.setdefault(op, []).append((nw_idx, nid))
                    elif name_low in _SET_COIL_NAMES:
                        set_coil_sites.setdefault(op, []).append((nw_idx, nid))
                    elif name_low in _RESET_COIL_NAMES:
                        reset_coil_sites.setdefault(op, []).append((nw_idx, nid))

            # OZ003: Unguarded motion command
            if name_low in _MOTION_CALL_NAMES:
                exec_val = next(
                    (str(v).strip() for k, v in pins.items() if k.strip().lower() == "execute"),
                    None,
                )
                has_wired_exec = "execute" in wired_pins_by_uid.get(uid, set())
                if not has_wired_exec and (exec_val is None or exec_val == "" or exec_val.lower() in _UNGUARDED_LITERALS):
                    inst = el.get("instance") or name
                    findings.append(
                        {
                            "rule_id": "OZ003",
                            "severity": "WARNING",
                            "nid": nid,
                            "network_index": nw_idx,
                            "symbol": str(inst),
                            "message": f"Unguarded motion command {name} ({inst}): Execute has no gating operand (or is constant {exec_val or 'empty'}).",
                        }
                    )

            # Collect FB instance DB sites for OZ004
            inst = el.get("instance")
            if inst and not str(inst).startswith("Inst#"):
                instance_sites.setdefault(str(inst), []).append((nw_idx, nid, name))

            # OZ005: Unresolved symbol reference (Ref#...)
            for pin_name, val in pins.items():
                sval = str(val or "")
                if sval.startswith("Ref#"):
                    findings.append(
                        {
                            "rule_id": "OZ005",
                            "severity": "INFO",
                            "nid": nid,
                            "network_index": nw_idx,
                            "symbol": sval,
                            "message": f"Unresolved symbol reference {sval} on {name}.{pin_name}.",
                        }
                    )

    # OZ001: Duplicate standard coil
    for op, sites in sorted(std_coil_sites.items()):
        if len(sites) >= 2:
            locs = ", ".join(f"NW{idx or '?'}" for idx, _ in sites)
            first_idx, first_nid = sites[0]
            findings.append(
                {
                    "rule_id": "OZ001",
                    "severity": "ERROR",
                    "nid": first_nid,
                    "network_index": first_idx,
                    "symbol": op,
                    "message": f"Duplicate standard coil writing to '{op}' in {len(sites)} locations ({locs}).",
                }
            )

    # OZ002: Set/Reset imbalance
    for op in sorted(set(set_coil_sites) | set(reset_coil_sites)):
        has_set = op in set_coil_sites
        has_rst = op in reset_coil_sites
        if has_set and not has_rst:
            first_idx, first_nid = set_coil_sites[op][0]
            findings.append(
                {
                    "rule_id": "OZ002",
                    "severity": "WARNING",
                    "nid": first_nid,
                    "network_index": first_idx,
                    "symbol": op,
                    "message": f"Set/Reset imbalance: '{op}' has SCoil without any matching RCoil.",
                }
            )
        elif has_rst and not has_set:
            first_idx, first_nid = reset_coil_sites[op][0]
            findings.append(
                {
                    "rule_id": "OZ002",
                    "severity": "WARNING",
                    "nid": first_nid,
                    "network_index": first_idx,
                    "symbol": op,
                    "message": f"Set/Reset imbalance: '{op}' has RCoil without any matching SCoil.",
                }
            )

    # OZ004: Duplicate FB instance DB
    for inst, sites in sorted(instance_sites.items()):
        if len(sites) >= 2:
            locs = ", ".join(f"NW{idx or '?'} ({blk})" for idx, _, blk in sites)
            first_idx, first_nid, _ = sites[0]
            findings.append(
                {
                    "rule_id": "OZ004",
                    "severity": "WARNING",
                    "nid": first_nid,
                    "network_index": first_idx,
                    "symbol": inst,
                    "message": f"Duplicate FB instance DB '{inst}' reused across {len(sites)} call sites ({locs}).",
                }
            )

    severity_rank = {"ERROR": 0, "WARNING": 1, "INFO": 2}
    findings.sort(key=lambda f: (severity_rank.get(f["severity"], 9), f["rule_id"], f.get("network_index") or 0, f["symbol"]))
    return findings


def format_lint_report(findings: list[dict[str, Any]]) -> str:
    """Format static PLC lint findings as a human-readable report."""
    if not findings:
        return "Lint: 0 findings (clean)."

    counts = {"ERROR": 0, "WARNING": 0, "INFO": 0}
    for f in findings:
        sev = f.get("severity", "INFO")
        counts[sev] = counts.get(sev, 0) + 1

    lines = [
        f"Lint: {len(findings)} finding(s) "
        f"({counts['ERROR']} error, {counts['WARNING']} warning, {counts['INFO']} info)"
    ]
    for f in findings:
        loc = f"NW{f['network_index']:02d}" if f.get("network_index") else "NW?"
        if f.get("nid"):
            loc += f" (NID:{f['nid']})"
        lines.append(f"  [{f['severity']}] {f['rule_id']} {loc} `{f['symbol']}`: {f['message']}")
    return "\n".join(lines)


def _sanitize_source_uri(source_uri: str) -> str:
    raw = (source_uri or "project").strip()
    if not raw:
        return "project"
    # Strip Windows drive letters or POSIX leading slashes to keep URI portable.
    if ntpath.splitdrive(raw)[0] or raw.startswith(("/", "\\")):
        name = ntpath.basename(raw.rstrip("/\\"))
        return name or "project"
    return raw.replace("\\", "/").lstrip("/") or "project"


def format_lint_sarif(
    findings: list[dict[str, Any]],
    *,
    source_uri: str = "project",
    tool_version: str | None = None,
) -> dict[str, Any]:
    """Format static PLC lint findings as a SARIF 2.1.0 dictionary."""
    if tool_version is None:
        from . import __version__

        tool_version = __version__

    artifact_uri = _sanitize_source_uri(source_uri)
    level_map = {"ERROR": "error", "WARNING": "warning", "INFO": "note"}

    rules = [
        {
            "id": r["id"],
            "name": r["name"],
            "shortDescription": {"text": r["shortDescription"]},
            "fullDescription": {"text": r["fullDescription"]},
            "defaultConfiguration": {"level": r["defaultLevel"]},
            "helpUri": r["helpUri"],
        }
        for r in LINT_RULES
    ]

    results: list[dict[str, Any]] = []
    for f in findings:
        rule_id = str(f.get("rule_id") or "OZ005")
        sev = str(f.get("severity") or "INFO").upper()
        level = level_map.get(sev, "note")
        nw_idx = f.get("network_index")
        nid = f.get("nid")
        symbol = str(f.get("symbol") or "")
        start_line = max(1, int(nw_idx)) if isinstance(nw_idx, int) and nw_idx > 0 else 1

        nw_label = f"NW{nw_idx:02d}" if isinstance(nw_idx, int) else "NW?"
        if nid:
            nw_label += f" (NID:{nid})"

        fp_seed = f"{rule_id}|{symbol}|{nid if nid is not None else nw_idx}"
        fp = hashlib.sha256(fp_seed.encode("utf-8")).hexdigest()[:16]

        results.append(
            {
                "ruleId": rule_id,
                "level": level,
                "message": {"text": str(f.get("message") or "")},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": artifact_uri},
                            "region": {"startLine": start_line},
                        },
                        "logicalLocations": [
                            {"name": nw_label, "kind": "network"},
                            {"name": symbol or "<unknown>", "kind": "symbol"},
                        ],
                    }
                ],
                "partialFingerprints": {"openZapFindingId/v1": fp},
            }
        )

    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "open-zap",
                        "version": tool_version,
                        "informationUri": _INFO_URI,
                        "rules": rules,
                    }
                },
                "results": results,
            }
        ],
    }


def write_lint_sarif(
    findings: list[dict[str, Any]],
    out_path: str | Path,
    *,
    source_uri: str = "project",
    tool_version: str | None = None,
) -> Path:
    """Write SARIF 2.1.0 lint output to `out_path` and return the Path."""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    sarif = format_lint_sarif(findings, source_uri=source_uri, tool_version=tool_version)
    target.write_text(json.dumps(sarif, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target
