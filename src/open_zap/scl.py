"""
scl.py — Zero-dependency offline Siemens TIA Portal <SCLSource> XML token
decoder for reconstructing Structured Control Language (SCL) blocks from
PEData.plf zlib chains.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any

from .limits import parse_xml_safe

_TOKEN_MAP: dict[str, str] = {
    # Punctuation & operators
    "BracO": "(",
    "BracC": ")",
    "SqBracO": "[",
    "SqBracC": "]",
    "Comma": ",",
    "Dot": ".",
    "FiSt": ";",
    "Colon": ":",
    "OpAs": ":=",
    "OpPa": "=>",
    "OpPl": "+",
    "OpMi": "-",
    "OpMu": "*",
    "OpDi": "/",
    "OpE": "=",
    "OpU": "<>",
    "OpL": "<",
    "OpG": ">",
    "OpLE": "<=",
    "OpGE": ">=",
    "OpAND": "AND",
    "OpOR": "OR",
    "OpXOR": "XOR",
    "OpNOT": "NOT",
    "OpMOD": "MOD",
    # Keywords
    "KwTHEN": "THEN",
    "KwELSE": "ELSE",
    "KwELSIF": "ELSIF",
    "KwENDIF": "END_IF",
    "KwCASE": "CASE",
    "KwOF": "OF",
    "KwENDCASE": "END_CASE",
    "KwFOR": "FOR",
    "KwTO": "TO",
    "KwBY": "BY",
    "KwDO": "DO",
    "KwENDFOR": "END_FOR",
    "KwWHILE": "WHILE",
    "KwENDWHILE": "END_WHILE",
    "KwREPEAT": "REPEAT",
    "KwUNTIL": "UNTIL",
    "KwENDREPEAT": "END_REPEAT",
    "KwRETURN": "RETURN",
    "KwEXIT": "EXIT",
    "KwCONTINUE": "CONTINUE",
    "KwREGION": "REGION",
    "KwENDREGION": "END_REGION",
}

_SCL_BLOCK_RE = re.compile(rb"<SCLSource\b[^>]*>.*?</SCLSource>", re.DOTALL)
_REGION_RE = re.compile(r"^\s*REGION\s+(.+?)\s*$", re.MULTILINE)


def _local_tag(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _safe_int(val: str | None, default: int = 1) -> int:
    try:
        return max(0, int(str(val)))
    except (TypeError, ValueError):
        return default


def _add_unique(items: list[str], seen: set[str], value: str) -> None:
    v = value.strip()
    if v and v not in seen:
        seen.add(v)
        items.append(v)


def decode_scl_source(xml_str: str) -> dict[str, Any]:
    """
    Decode a Siemens TIA Portal `<SCLSource>` XML token tree into verbatim SCL text.

    Returns:
        {
            "version": str,
            "code": str,
            "symbols": list[str],
            "calls": list[str],
            "line_count": int,
        }
    """
    root = parse_xml_safe(xml_str.strip())
    version = str(root.attrib.get("Version") or root.attrib.get("version") or "")

    # Locate <RootStatements> if present; otherwise walk the root directly.
    target: ET.Element = root
    for child in root.iter():
        if _local_tag(child.tag) == "RootStatements":
            target = child
            break

    chunks: list[str] = []
    symbols: list[str] = []
    seen_symbols: set[str] = set()
    calls: list[str] = []
    seen_calls: set[str] = set()

    def walk(node: ET.Element) -> None:
        tag = _local_tag(node.tag)
        attrib = node.attrib

        if tag == "BL":
            chunks.append(" " * _safe_int(attrib.get("NumBLs"), 1))
            return
        if tag == "NL":
            chunks.append("\n")
            return
        if tag == "LC":
            chunks.append("//" + attrib.get("TE", ""))
            return
        if tag == "BC":
            chunks.append("(*" + attrib.get("TE", "") + "*)")
            return
        if tag in _TOKEN_MAP:
            chunks.append(_TOKEN_MAP[tag])
            return
        if tag == "Statement":
            te = attrib.get("TE")
            if te:
                chunks.append(te)
            for ch in node:
                walk(ch)
            return
        if tag in ("SymVa", "SymPa"):
            odn = attrib.get("ODN", "")
            if odn:
                chunks.append(odn)
                _add_unique(symbols, seen_symbols, odn)
            for ch in node:
                walk(ch)
            return
        if tag == "Sub":
            odn = attrib.get("ODN", "")
            if odn:
                chunks.append(odn)
                _add_unique(calls, seen_calls, odn)
            for ch in node:
                walk(ch)
            return
        if tag == "Const":
            chunks.append(attrib.get("TE", ""))
            return

        # Generic container node (RootStatements, Param, Expr, etc.)
        for ch in node:
            walk(ch)

    walk(target)
    code = "".join(chunks)
    line_count = len(code.splitlines()) if code else 0
    return {
        "version": version,
        "code": code,
        "symbols": symbols,
        "calls": calls,
        "line_count": line_count,
    }


def _infer_scl_name(code: str, index: int) -> str:
    m = _REGION_RE.search(code)
    if m:
        raw = m.group(1).strip()
        cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", raw).strip("_")
        if cleaned:
            return cleaned[:48]
    for line in code.splitlines():
        s = line.strip()
        if s.startswith("//"):
            comment = s.lstrip("/").strip()
            cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", comment).strip("_")
            if cleaned:
                return cleaned[:48]
    return f"SCL_Block_{index:02d}"


def parse_scl_sources(sources: list[tuple[str, bytes]]) -> list[dict[str, Any]]:
    """
    Scan `(source_label, raw_bytes)` buffers for `<SCLSource>...</SCLSource>`
    XML blocks, decode them, deduplicate identical code payloads, and return
    structured block entries for `project["scl_blocks"]`.
    """
    blocks: list[dict[str, Any]] = []
    seen_code: set[str] = set()

    for source_label, blob in sources:
        if b"<SCLSource" not in blob:
            continue
        for match in _SCL_BLOCK_RE.finditer(blob):
            xml_text = match.group(0).decode("utf-8", errors="replace")
            try:
                decoded = decode_scl_source(xml_text)
            except ET.ParseError:
                continue
            code = decoded["code"]
            if not code.strip() or code in seen_code:
                continue
            seen_code.add(code)
            idx = len(blocks) + 1
            inferred = _infer_scl_name(code, idx)
            blocks.append(
                {
                    "index": idx,
                    "name": inferred,
                    "inferred_name": inferred,
                    "source": source_label,
                    "version": decoded["version"],
                    "line_count": decoded["line_count"],
                    "code": code,
                    "symbols": decoded["symbols"],
                    "calls": decoded["calls"],
                }
            )

    return blocks
