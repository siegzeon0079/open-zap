"""
xref.py — Zero-dependency offline tag cross-reference engine with Read/Write
and dead-coil (write-only) / external-input (read-only) classification.
"""

from __future__ import annotations

import re
from typing import Any

_COIL_NAMES = {"coil", "ncoil", "pcoil", "scoil", "rcoil", "setcoil", "resetcoil"}
_CONTACT_NAMES = {"contact", "pcontact", "ncontact"}

_OUTPUT_PINS = {
    "done",
    "busy",
    "active",
    "error",
    "errorid",
    "status",
    "commandaborted",
    "invelocity",
    "inposition",
    "q",
    "et",
    "out",
    "ret_val",
    "eno",
}

_BOOL_LITERALS = {"true", "false", "bool#true", "bool#false"}
_NUMBER_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_TYPED_LITERAL_RE = re.compile(
    r"^(?:(?:S|U|D|L)?(?:INT|WORD|BYTE)|L?REAL|BOOL|TIME|LTIME|S5T(?:IME)?|T|LT|DATE|D|TOD|DT|LDT|STRING|WSTRING|CHAR|WCHAR)#",
    re.IGNORECASE,
)
_BASE_LITERAL_RE = re.compile(r"^(?:2|8|16)#[0-9A-Fa-f_]+$")


def _is_ignored_symbol(value: Any, literal_symbols: set[str]) -> bool:
    if value is None:
        return True
    s = str(value).strip()
    if not s:
        return True
    if s in literal_symbols:
        return True
    if s.startswith(("Ref#", "Inst#")):
        return True
    if s.lower() in _BOOL_LITERALS:
        return True
    if _NUMBER_RE.match(s):
        return True
    if _TYPED_LITERAL_RE.match(s):
        return True
    if _BASE_LITERAL_RE.match(s):
        return True
    if (len(s) >= 2 and s[0] == "'" and s[-1] == "'") or s == '""':
        return True
    return False


def _is_output_pin(pin_name: str) -> bool:
    low = pin_name.strip().lower()
    return low in _OUTPUT_PINS or low.startswith("out")


def _classify_access(kind: str, element_name: str, pin_name: str) -> str:
    """Return 'write' or 'read' for a given LAD element/pin."""
    name_low = element_name.strip().lower()
    if kind != "Call":
        if name_low in _COIL_NAMES:
            return "write"
        if name_low in _CONTACT_NAMES:
            return "read"
        if name_low == "move":
            return "write" if _is_output_pin(pin_name) else "read"
        if name_low == "sel":
            return "write" if _is_output_pin(pin_name) else "read"
    return "write" if _is_output_pin(pin_name) else "read"


def _ensure_entry(symbols: dict[str, dict[str, Any]], sym: str) -> dict[str, Any]:
    if sym not in symbols:
        symbols[sym] = {
            "reads": [],
            "writes": [],
            "classification": "",
        }
    return symbols[sym]


def build_xref(project: dict[str, Any]) -> dict[str, Any]:
    """
    Build a Read/Write tag cross-reference across all networks in a project dict.

    Returns a dict with:
      - project_name
      - symbols: {symbol: {reads, writes, classification}}
      - call_sites: [{network_index, nid, element, instance}]
      - summary stats: total_symbols, internal_count, write_only_count,
        read_only_count, write_only_symbols, read_only_symbols
    """
    symbols: dict[str, dict[str, Any]] = {}
    call_sites: list[dict[str, Any]] = []

    for nw in project.get("networks") or []:
        nw_idx = nw.get("index")
        nid = nw.get("nid")

        literal_symbols: set[str] = set()
        non_literal_symbols: set[str] = set()
        for det in nw.get("operand_details") or []:
            sym = str(det.get("symbol") or "").strip()
            if not sym:
                continue
            if det.get("is_literal"):
                literal_symbols.add(sym)
            else:
                non_literal_symbols.add(sym)
        literal_symbols -= non_literal_symbols

        for el in nw.get("elements") or []:
            kind = str(el.get("kind") or "Part")
            name = str(el.get("name") or "").strip()
            pins = el.get("pins") or {}

            # Record FB instance call sites so users can track every network
            # where an FB instance or Technology Object is invoked.
            inst = el.get("instance")
            if kind == "Call" and inst is not None:
                inst_str = str(inst).strip()
                if inst_str and not inst_str.startswith(("Ref#", "Inst#")):
                    call_sites.append(
                        {
                            "network_index": nw_idx,
                            "nid": nid,
                            "element": name,
                            "instance": inst_str,
                        }
                    )
                    entry = _ensure_entry(symbols, inst_str)
                    rec = {
                        "network_index": nw_idx,
                        "nid": nid,
                        "element": name,
                        "pin": "instance",
                    }
                    entry["reads"].append(rec)
                    entry["writes"].append(rec)

            for pin_name, val in pins.items():
                if _is_ignored_symbol(val, literal_symbols):
                    continue
                sym = str(val).strip()
                access = _classify_access(kind, name, str(pin_name))
                entry = _ensure_entry(symbols, sym)
                rec = {
                    "network_index": nw_idx,
                    "nid": nid,
                    "element": name,
                    "pin": str(pin_name),
                }
                if access == "write":
                    entry["writes"].append(rec)
                else:
                    entry["reads"].append(rec)

    sorted_symbols: dict[str, dict[str, Any]] = {}
    write_only_symbols: list[str] = []
    read_only_symbols: list[str] = []
    internal_count = 0

    for sym in sorted(symbols):
        entry = symbols[sym]
        has_r = bool(entry["reads"])
        has_w = bool(entry["writes"])
        if has_r and has_w:
            cls = "internal"
            internal_count += 1
        elif has_w:
            cls = "write_only"
            write_only_symbols.append(sym)
        else:
            cls = "read_only"
            read_only_symbols.append(sym)
        entry["classification"] = cls
        sorted_symbols[sym] = entry

    return {
        "project_name": project.get("project_name") or "project",
        "symbols": sorted_symbols,
        "call_sites": call_sites,
        "total_symbols": len(sorted_symbols),
        "internal_count": internal_count,
        "write_only_count": len(write_only_symbols),
        "read_only_count": len(read_only_symbols),
        "write_only_symbols": write_only_symbols,
        "read_only_symbols": read_only_symbols,
    }


def _format_nw(rec: dict[str, Any]) -> str:
    idx = rec.get("network_index")
    label = f"NW{idx:02d}" if isinstance(idx, int) else "NW?"
    elem = rec.get("element") or ""
    pin = rec.get("pin") or ""
    if elem and pin:
        return f"{label} ({elem}.{pin})"
    return label


def format_xref_markdown(xref: dict[str, Any], symbol_filter: str | None = None) -> str:
    """Format a cross-reference dict as Markdown summary + table."""
    all_symbols: dict[str, dict[str, Any]] = xref.get("symbols") or {}
    if symbol_filter:
        needle = symbol_filter.lower()
        items = [(sym, data) for sym, data in all_symbols.items() if needle in sym.lower()]
    else:
        items = list(all_symbols.items())

    proj = xref.get("project_name") or "project"
    lines = [
        f"# Tag Cross-Reference: {proj}",
        "",
        f"- **Total symbols:** {xref.get('total_symbols', len(all_symbols))}",
        f"- **Internal (R+W):** {xref.get('internal_count', 0)}",
        f"- **Write-only (outputs / dead coils):** {xref.get('write_only_count', 0)}",
        f"- **Read-only (inputs / HMI / DB):** {xref.get('read_only_count', 0)}",
    ]
    if symbol_filter:
        lines.append(f"- **Filter:** `{symbol_filter}` ({len(items)} match(es))")
    lines.append("")

    if not items:
        lines.append("No matching symbols found.")
        return "\n".join(lines)

    lines.append("| Symbol | Class | Reads | Writes | Locations |")
    lines.append("| --- | --- | ---: | ---: | --- |")
    for sym, data in items:
        reads = data.get("reads") or []
        writes = data.get("writes") or []
        locs: list[str] = []
        for r in reads:
            locs.append(f"R:{_format_nw(r)}")
        for w in writes:
            locs.append(f"W:{_format_nw(w)}")
        loc_str = ", ".join(locs) if locs else "-"
        lines.append(f"| `{sym}` | `{data.get('classification', '')}` | {len(reads)} | {len(writes)} | {loc_str} |")

    return "\n".join(lines)
