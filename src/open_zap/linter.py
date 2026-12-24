"""
linter.py — Zero-dependency static PLC linter (OZ001-OZ008)
for extracted open-zap TIA Portal LAD and SCL projects.
"""

from __future__ import annotations

import hashlib
import json
import ntpath
from pathlib import Path
from typing import Any

from .xref import _SCL_VAR_OPENERS, _tokenize_scl, mask_scl_comments_and_strings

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
    {
        "id": "OZ006",
        "name": "SclCaseMissingElse",
        "shortDescription": "SCL CASE statement is missing an ELSE branch.",
        "fullDescription": "A CASE ... OF block without an ELSE branch can silently skip unhandled state-machine values on a PLC.",
        "defaultLevel": "warning",
        "helpUri": _HELP_URI,
    },
    {
        "id": "OZ007",
        "name": "SclUnboundedLoop",
        "shortDescription": "SCL unbounded loop (WHILE TRUE / REPEAT UNTIL FALSE) lacks EXIT or RETURN.",
        "fullDescription": "An unbounded loop without an EXIT or RETURN inside its body can overrun the PLC scan-cycle watchdog and trigger an OB80 CPU STOP.",
        "defaultLevel": "warning",
        "helpUri": _HELP_URI,
    },
    {
        "id": "OZ008",
        "name": "SclEmptyControlBlock",
        "shortDescription": "Empty SCL IF/ELSIF/ELSE branch.",
        "fullDescription": "An IF, ELSIF, or ELSE branch containing only whitespace or comments may indicate incomplete or dead control logic.",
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


def _strip_outer_parens(vals: list[str]) -> list[str]:
    out = list(vals)
    while len(out) >= 2 and out[0] == "(" and out[-1] == ")":
        out = out[1:-1]
    return out


def _lint_scl_block(blk: dict[str, Any]) -> list[dict[str, Any]]:
    """Run static SCL lint rules OZ006-OZ008 on a single SCL block."""
    code = str(blk.get("code") or "")
    if not code.strip():
        return []

    block_idx = blk.get("index")
    block_title = str(blk.get("name") or blk.get("inferred_name") or "").strip() or (
        f"Block_{block_idx}" if block_idx is not None else "SCL_Block"
    )
    masked = mask_scl_comments_and_strings(code)
    tokens = _tokenize_scl(masked)
    n = len(tokens)
    findings: list[dict[str, Any]] = []
    stack: list[dict[str, Any]] = []
    in_var_block = False

    def _emit(rule_id: str, severity: str, line_no: int, message: str) -> None:
        findings.append(
            {
                "rule_id": rule_id,
                "severity": severity,
                "nid": None,
                "network_index": None,
                "source": "scl",
                "block_index": block_idx,
                "block_title": block_title,
                "line": line_no,
                "symbol": block_title,
                "message": message,
            }
        )

    def _mark_if_nonempty() -> None:
        if stack and stack[-1]["kind"] == "IF":
            stack[-1]["branch_has_tokens"] = True

    i = 0
    while i < n:
        kind, val, line_no = tokens[i]
        up = val.upper() if kind == "IDENT" else ""

        if kind == "IDENT":
            if up in _SCL_VAR_OPENERS:
                in_var_block = True
                i += 1
                continue
            if up == "END_VAR":
                in_var_block = False
                i += 1
                continue

        if in_var_block:
            i += 1
            continue

        if kind == "IDENT" and up == "IF":
            _mark_if_nonempty()
            j = i + 1
            while j < n and not (tokens[j][0] == "IDENT" and tokens[j][1].upper() == "THEN"):
                j += 1
            stack.append(
                {
                    "kind": "IF",
                    "line": line_no,
                    "branch_line": line_no,
                    "branch_kind": "IF",
                    "branch_has_tokens": False,
                }
            )
            i = j + 1 if j < n else j
            continue

        if kind == "IDENT" and up == "ELSIF":
            if stack and stack[-1]["kind"] == "IF":
                top = stack[-1]
                if not top["branch_has_tokens"]:
                    _emit(
                        "OZ008",
                        "INFO",
                        top["branch_line"],
                        f"Empty {top['branch_kind']} branch in '{block_title}' at line {top['branch_line']}.",
                    )
                j = i + 1
                while j < n and not (tokens[j][0] == "IDENT" and tokens[j][1].upper() == "THEN"):
                    j += 1
                top["branch_line"] = line_no
                top["branch_kind"] = "ELSIF"
                top["branch_has_tokens"] = False
                i = j + 1 if j < n else j
                continue

        if kind == "IDENT" and up == "ELSE":
            if stack and stack[-1]["kind"] == "IF":
                top = stack[-1]
                if not top["branch_has_tokens"]:
                    _emit(
                        "OZ008",
                        "INFO",
                        top["branch_line"],
                        f"Empty {top['branch_kind']} branch in '{block_title}' at line {top['branch_line']}.",
                    )
                top["branch_line"] = line_no
                top["branch_kind"] = "ELSE"
                top["branch_has_tokens"] = False
                i += 1
                continue
            if stack and stack[-1]["kind"] == "CASE":
                stack[-1]["has_else"] = True
                i += 1
                continue

        if kind == "IDENT" and up == "END_IF":
            if stack and stack[-1]["kind"] == "IF":
                top = stack.pop()
                if not top["branch_has_tokens"]:
                    _emit(
                        "OZ008",
                        "INFO",
                        top["branch_line"],
                        f"Empty {top['branch_kind']} branch in '{block_title}' at line {top['branch_line']}.",
                    )
                if i + 1 < n and tokens[i + 1][1] == ";":
                    i += 1
            i += 1
            continue

        if kind == "IDENT" and up == "CASE":
            _mark_if_nonempty()
            j = i + 1
            while j < n and not (tokens[j][0] == "IDENT" and tokens[j][1].upper() == "OF"):
                j += 1
            stack.append({"kind": "CASE", "line": line_no, "has_else": False})
            i = j + 1 if j < n else j
            continue

        if kind == "IDENT" and up == "END_CASE":
            if stack and stack[-1]["kind"] == "CASE":
                top = stack.pop()
                if not top["has_else"]:
                    _emit(
                        "OZ006",
                        "WARNING",
                        top["line"],
                        f"CASE statement in '{block_title}' at line {top['line']} is missing an ELSE branch.",
                    )
                if i + 1 < n and tokens[i + 1][1] == ";":
                    i += 1
            i += 1
            continue

        if kind == "IDENT" and up == "WHILE":
            _mark_if_nonempty()
            j = i + 1
            cond: list[str] = []
            while j < n and not (tokens[j][0] == "IDENT" and tokens[j][1].upper() == "DO"):
                cond.append(tokens[j][1].upper())
                j += 1
            stripped = _strip_outer_parens(cond)
            unbounded = stripped in (["TRUE"], ["1"])
            stack.append({"kind": "WHILE", "line": line_no, "unbounded_cond": unbounded, "has_escape": False})
            i = j + 1 if j < n else j
            continue

        if kind == "IDENT" and up == "END_WHILE":
            if stack and stack[-1]["kind"] == "WHILE":
                top = stack.pop()
                if top["unbounded_cond"] and not top["has_escape"]:
                    _emit(
                        "OZ007",
                        "WARNING",
                        top["line"],
                        f"Unbounded WHILE TRUE loop in '{block_title}' at line {top['line']} has no EXIT or RETURN.",
                    )
                if i + 1 < n and tokens[i + 1][1] == ";":
                    i += 1
            i += 1
            continue

        if kind == "IDENT" and up == "REPEAT":
            _mark_if_nonempty()
            stack.append({"kind": "REPEAT", "line": line_no, "unbounded_cond": False, "has_escape": False})
            i += 1
            continue

        if kind == "IDENT" and up == "UNTIL":
            if stack and stack[-1]["kind"] == "REPEAT":
                j = i + 1
                cond = []
                while j < n and not (tokens[j][0] == "IDENT" and tokens[j][1].upper() == "END_REPEAT"):
                    if tokens[j][1] != ";":
                        cond.append(tokens[j][1].upper())
                    j += 1
                stripped = _strip_outer_parens(cond)
                stack[-1]["unbounded_cond"] = stripped in (["FALSE"], ["0"])
                i = j
                continue

        if kind == "IDENT" and up == "END_REPEAT":
            if stack and stack[-1]["kind"] == "REPEAT":
                top = stack.pop()
                if top["unbounded_cond"] and not top["has_escape"]:
                    _emit(
                        "OZ007",
                        "WARNING",
                        top["line"],
                        f"Unbounded REPEAT ... UNTIL FALSE loop in '{block_title}' at line {top['line']} has no EXIT or RETURN.",
                    )
                if i + 1 < n and tokens[i + 1][1] == ";":
                    i += 1
            i += 1
            continue

        if kind == "IDENT" and up == "FOR":
            _mark_if_nonempty()
            j = i + 1
            while j < n and not (tokens[j][0] == "IDENT" and tokens[j][1].upper() == "DO"):
                j += 1
            stack.append({"kind": "FOR", "line": line_no, "has_escape": False})
            i = j + 1 if j < n else j
            continue

        if kind == "IDENT" and up == "END_FOR":
            if stack and stack[-1]["kind"] == "FOR":
                stack.pop()
                if i + 1 < n and tokens[i + 1][1] == ";":
                    i += 1
            i += 1
            continue

        if kind == "IDENT" and up == "EXIT":
            _mark_if_nonempty()
            for frame in reversed(stack):
                if frame["kind"] in ("WHILE", "FOR", "REPEAT"):
                    frame["has_escape"] = True
                    break
            i += 1
            continue

        if kind == "IDENT" and up == "RETURN":
            _mark_if_nonempty()
            for frame in stack:
                if frame["kind"] in ("WHILE", "FOR", "REPEAT"):
                    frame["has_escape"] = True
            i += 1
            continue

        _mark_if_nonempty()
        i += 1

    return findings


def lint_project(project: dict[str, Any]) -> list[dict[str, Any]]:
    """Run static PLC ladder and SCL rules OZ001-OZ008 on an extracted project dict."""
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

    for blk in project.get("scl_blocks") or []:
        findings.extend(_lint_scl_block(blk))

    severity_rank = {"ERROR": 0, "WARNING": 1, "INFO": 2}
    findings.sort(
        key=lambda f: (
            severity_rank.get(f["severity"], 9),
            f["rule_id"],
            f.get("network_index") or f.get("line") or 0,
            f["symbol"],
        )
    )
    return findings


def _format_finding_loc(f: dict[str, Any]) -> str:
    if isinstance(f.get("network_index"), int):
        loc = f"NW{f['network_index']:02d}"
        if f.get("nid"):
            loc += f" (NID:{f['nid']})"
        return loc
    if f.get("source") == "scl" or f.get("block_title") or f.get("block_index") is not None:
        title = f.get("block_title")
        bidx = f.get("block_index")
        line = f.get("line")
        loc = f"SCL:{title}" if title else f"SCL#{bidx or '?'}"
        if line is not None:
            loc += f":L{line}"
        return loc
    return "NW?"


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
        loc = _format_finding_loc(f)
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
        line_no = f.get("line")
        start_line = max(1, int(line_no or nw_idx or 1)) if (line_no or nw_idx) else 1

        if isinstance(nw_idx, int):
            nw_label = f"NW{nw_idx:02d}"
            if nid:
                nw_label += f" (NID:{nid})"
            loc_kind = "network"
        elif f.get("source") == "scl" or f.get("block_title") or f.get("block_index") is not None:
            nw_label = _format_finding_loc(f)
            loc_kind = "block"
        else:
            nw_label = "NW?"
            loc_kind = "network"

        if nid is not None:
            fp_loc: Any = nid
        elif f.get("source") == "scl" or f.get("block_title") or f.get("block_index") is not None:
            fp_loc = f"scl:{f.get('block_title') or f.get('block_index')}:{line_no}"
        else:
            fp_loc = nw_idx
        fp_seed = f"{rule_id}|{symbol}|{fp_loc}"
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
                            {"name": nw_label, "kind": loc_kind},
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
