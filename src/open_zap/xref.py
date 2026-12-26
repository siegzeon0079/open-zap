"""
xref.py — Zero-dependency offline tag cross-reference engine with Read/Write
and dead-coil (write-only) / external-input (read-only) classification
across both LAD networks and SCL blocks.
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

_SCL_KEYWORDS = {
    "IF", "THEN", "ELSIF", "ELSE", "END_IF",
    "CASE", "OF", "END_CASE",
    "FOR", "TO", "BY", "DO", "END_FOR",
    "WHILE", "END_WHILE",
    "REPEAT", "UNTIL", "END_REPEAT",
    "RETURN", "EXIT", "CONTINUE",
    "REGION", "END_REGION",
    "AND", "OR", "XOR", "NOT", "MOD",
    "TRUE", "FALSE",
    "VAR", "VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT", "VAR_TEMP",
    "VAR_STAT", "VAR_CONSTANT", "VAR_GLOBAL", "END_VAR",
    "BEGIN", "FUNCTION", "FUNCTION_BLOCK", "END_FUNCTION", "END_FUNCTION_BLOCK",
    "ORGANIZATION_BLOCK", "END_ORGANIZATION_BLOCK",
    "DATA_BLOCK", "END_DATA_BLOCK",
    "TYPE", "END_TYPE", "STRUCT", "END_STRUCT",
    "PROGRAM", "END_PROGRAM", "CONST", "END_CONST",
    "TITLE", "VERSION", "AUTHOR", "NAME", "FAMILY",
    "ARRAY", "AT", "RETAIN", "NON_RETAIN", "READ_ONLY",
    "KNOW_HOW_PROTECT", "S7_OPTIMIZED_ACCESS", "GOTO", "LABEL",
}

_SCL_TYPES = {
    "BOOL", "BYTE", "WORD", "DWORD", "LWORD",
    "SINT", "USINT", "INT", "UINT", "DINT", "UDINT", "LINT", "ULINT",
    "REAL", "LREAL",
    "TIME", "LTIME", "S5TIME", "DATE", "TIME_OF_DAY", "TOD", "DATE_AND_TIME", "DT", "LDT", "DTL",
    "STRING", "WSTRING", "CHAR", "WCHAR",
    "VOID", "ANY", "POINTER", "VARIANT",
    "HW_IO", "HW_ANY", "HW_DEVICE", "HW_SUBMODULE", "OB_ANY", "DB_ANY",
    "TON", "TOF", "TP", "TONR", "CTU", "CTD", "CTUD", "R_TRIG", "F_TRIG",
}

_SCL_VAR_OPENERS = {
    "VAR", "VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT",
    "VAR_TEMP", "VAR_STAT", "VAR_CONSTANT", "VAR_GLOBAL",
}

_SCL_TOKEN_RE = re.compile(
    r"""
    (?P<LIT>
        (?:2|8|16)\#[0-9A-Fa-f_]+
        | [A-Za-z][A-Za-z0-9_]*\#[A-Za-z0-9_.:+\-]+
        | \d+(?:\.\d+)?(?:[eE][+-]?\d+)?
    )
    | (?P<IDENT>(?:"[^"]+"|[A-Za-z_][A-Za-z0-9_]*)(?:\s*\.\s*(?:"[^"]+"|[A-Za-z_][A-Za-z0-9_]*))*)
    | (?P<OP>:=|=>|<=|>=|<>|[+\-*/=<>:;,.()\[\]])
    """,
    re.VERBOSE,
)


def mask_scl_comments_and_strings(code: str) -> str:
    """
    Replace SCL comments (//..., (*...*), /*...*/) and single-quoted string
    literals ('...') with spaces while preserving every newline so 1-based line
    numbers remain exact.
    """
    out: list[str] = []
    n = len(code)
    i = 0
    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""
        # Line comment //
        if ch == "/" and nxt == "/":
            while i < n and code[i] != "\n":
                out.append(" ")
                i += 1
            continue
        # Block comment (* ... *)
        if ch == "(" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n:
                if code[i] == "*" and i + 1 < n and code[i + 1] == ")":
                    out.append("  ")
                    i += 2
                    break
                out.append("\n" if code[i] == "\n" else " ")
                i += 1
            continue
        # C-style block comment /* ... */
        if ch == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n:
                if code[i] == "*" and i + 1 < n and code[i + 1] == "/":
                    out.append("  ")
                    i += 2
                    break
                out.append("\n" if code[i] == "\n" else " ")
                i += 1
            continue
        # Single-quoted string literal '...' (handles $' and '' escapes)
        if ch == "'":
            out.append(" ")
            i += 1
            while i < n:
                c = code[i]
                if c == "$" and i + 1 < n:
                    out.append("\n" if code[i + 1] == "\n" else "  ")
                    i += 2
                    continue
                if c == "'":
                    out.append(" ")
                    i += 1
                    if i < n and code[i] == "'":
                        out.append(" ")
                        i += 1
                        continue
                    break
                out.append("\n" if c == "\n" else " ")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _normalize_scl_ident(raw: str) -> str:
    """Strip Siemens double-quote wrappers around identifier segments."""
    parts = [p.strip() for p in raw.split(".")]
    cleaned: list[str] = []
    for p in parts:
        if len(p) >= 2 and p[0] == '"' and p[-1] == '"':
            cleaned.append(p[1:-1])
        else:
            cleaned.append(p)
    return ".".join(cleaned)


def _is_scl_keyword_or_type(ident: str) -> bool:
    if "." in ident:
        return False
    up = ident.upper()
    return up in _SCL_KEYWORDS or up in _SCL_TYPES


def _tokenize_scl(masked_code: str) -> list[tuple[str, str, int]]:
    """Return list of (kind, value, 1-based line_no) tokens from masked SCL."""
    tokens: list[tuple[str, str, int]] = []
    line_no = 1
    last_pos = 0
    for m in _SCL_TOKEN_RE.finditer(masked_code):
        start = m.start()
        line_no += masked_code.count("\n", last_pos, start)
        last_pos = start
        if m.group("LIT") is not None:
            tokens.append(("LIT", m.group("LIT"), line_no))
        elif m.group("IDENT") is not None:
            tokens.append(("IDENT", _normalize_scl_ident(m.group("IDENT")), line_no))
        elif m.group("OP") is not None:
            tokens.append(("OP", m.group("OP"), line_no))
    return tokens


def _scan_scl_block(
    blk: dict[str, Any],
    symbols: dict[str, dict[str, Any]],
    call_sites: list[dict[str, Any]],
) -> None:
    code = str(blk.get("code") or "")
    if not code.strip():
        return
    block_idx = blk.get("index")
    block_title = str(blk.get("name") or blk.get("inferred_name") or "").strip() or None

    masked = mask_scl_comments_and_strings(code)
    tokens = _tokenize_scl(masked)
    n = len(tokens)

    def _rec(line_no: int, pin: str) -> dict[str, Any]:
        return {
            "network_index": None,
            "nid": None,
            "source": "scl",
            "block_index": block_idx,
            "block_title": block_title,
            "line": line_no,
            "element": "SCL",
            "pin": pin,
        }

    def _add_write(sym: str, line_no: int, pin: str) -> None:
        if not sym or _is_scl_keyword_or_type(sym):
            return
        entry = _ensure_entry(symbols, sym)
        entry["writes"].append(_rec(line_no, pin))

    def _add_read(sym: str, line_no: int, pin: str = "expr") -> None:
        if not sym or _is_scl_keyword_or_type(sym):
            return
        entry = _ensure_entry(symbols, sym)
        entry["reads"].append(_rec(line_no, pin))

    def _matching_close(open_idx: int, open_ch: str, close_ch: str) -> int:
        depth = 0
        j = open_idx
        while j < n:
            if tokens[j][0] == "OP":
                if tokens[j][1] == open_ch:
                    depth += 1
                elif tokens[j][1] == close_ch:
                    depth -= 1
                    if depth == 0:
                        return j
            j += 1
        return n - 1

    def _scan_expr(start: int, end: int) -> None:
        """Scan an expression slice [start, end) for reads and nested calls."""
        j = start
        while j < end:
            kind, val, line_no = tokens[j]
            if kind == "IDENT":
                if j + 1 < end and tokens[j + 1] == ("OP", "(", tokens[j + 1][2]):
                    close_j = _matching_close(j + 1, "(", ")")
                    _scan_call(j, close_j)
                    j = close_j + 1
                    continue
                _add_read(val, line_no, "expr")
            j += 1

    def _scan_call(name_idx: int, close_paren_idx: int) -> None:
        """Scan `<callee>(...)` call arguments without treating formal param names as tags."""
        _, callee, call_line = tokens[name_idx]
        if not _is_scl_keyword_or_type(callee):
            call_sites.append(
                {
                    "network_index": None,
                    "nid": None,
                    "source": "scl",
                    "block_index": block_idx,
                    "block_title": block_title,
                    "line": call_line,
                    "element": "SCL",
                    "instance": callee,
                }
            )

        # Split top-level arguments inside (...) by ','
        arg_start = name_idx + 2
        depth = 0
        bdepth = 0
        args: list[tuple[int, int]] = []
        for k in range(arg_start, close_paren_idx):
            tk, tv, _ = tokens[k]
            if tk == "OP":
                if tv == "(":
                    depth += 1
                elif tv == ")":
                    depth -= 1
                elif tv == "[":
                    bdepth += 1
                elif tv == "]":
                    bdepth -= 1
                elif tv == "," and depth == 0 and bdepth == 0:
                    args.append((arg_start, k))
                    arg_start = k + 1
        if arg_start < close_paren_idx:
            args.append((arg_start, close_paren_idx))

        for a_s, a_e in args:
            if a_s >= a_e:
                continue
            # Check for `FormalParam := <expr>` or `FormalParam => <target>`
            if (
                a_s + 1 < a_e
                and tokens[a_s][0] == "IDENT"
                and tokens[a_s + 1][0] == "OP"
                and tokens[a_s + 1][1] in (":=", "=>")
            ):
                op = tokens[a_s + 1][1]
                if op == ":=":
                    _scan_expr(a_s + 2, a_e)
                else:
                    # OutParam => <target> (ignore formal param; target is Write)
                    if a_s + 2 < a_e and tokens[a_s + 2][0] == "IDENT":
                        t_val, t_line = tokens[a_s + 2][1], tokens[a_s + 2][2]
                        _add_write(t_val, t_line, "out_param")
                        if a_s + 3 < a_e:
                            _scan_expr(a_s + 3, a_e)
                    else:
                        _scan_expr(a_s + 2, a_e)
            else:
                _scan_expr(a_s, a_e)

    # Walk top-level statements, skipping VAR...END_VAR declarations
    in_var_block = False
    i = 0
    while i < n:
        kind, val, line_no = tokens[i]
        if kind == "IDENT":
            up = val.upper()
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

        # FOR <loop_var> := <start> TO <end> [BY <step>] DO
        if (
            kind == "IDENT"
            and val.upper() == "FOR"
            and i + 2 < n
            and tokens[i + 1][0] == "IDENT"
            and tokens[i + 2][0] == "OP"
            and tokens[i + 2][1] == ":="
        ):
            _add_write(tokens[i + 1][1], tokens[i + 1][2], "for_var")
            j = i + 3
            while j < n and not (tokens[j][0] == "IDENT" and tokens[j][1].upper() == "DO"):
                j += 1
            _scan_expr(i + 3, j)
            i = j + 1
            continue

        # Call at statement level: `Callee(...)`
        if kind == "IDENT" and i + 1 < n and tokens[i + 1][0] == "OP" and tokens[i + 1][1] == "(":
            close_i = _matching_close(i + 1, "(", ")")
            _scan_call(i, close_i)
            i = close_i + 1
            continue

        # Assignment LHS: `Ident [ [...] ] [.field...] := <rhs>`
        if kind == "IDENT" and not _is_scl_keyword_or_type(val):
            j = i + 1
            bracket_slices: list[tuple[int, int]] = []
            while j < n and tokens[j][0] == "OP" and tokens[j][1] in ("[", "."):
                if tokens[j][1] == "[":
                    close_b = _matching_close(j, "[", "]")
                    bracket_slices.append((j + 1, close_b))
                    j = close_b + 1
                elif tokens[j][1] == ".":
                    j += 2  # skip `.field`
            if j < n and tokens[j][0] == "OP" and tokens[j][1] == ":=":
                _add_write(val, line_no, "assign")
                for bs, be in bracket_slices:
                    _scan_expr(bs, be)
                i = j + 1
                continue

            _add_read(val, line_no, "expr")

        i += 1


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
    return bool((len(s) >= 2 and s[0] == "'" and s[-1] == "'") or s == '""')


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

    for blk in project.get("scl_blocks") or []:
        _scan_scl_block(blk, symbols, call_sites)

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
    if rec.get("source") == "scl" or rec.get("network_index") is None:
        title = rec.get("block_title")
        bidx = rec.get("block_index")
        line = rec.get("line")
        head = f"SCL:{title}" if title else f"SCL#{bidx or '?'}"
        if line is not None:
            head += f":L{line}"
        return head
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
