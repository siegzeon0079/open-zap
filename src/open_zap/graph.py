"""
graph.py — Clean-room TIA Portal GRAPH (SFC) parser & ISA-101 SVG/Markdown renderer.

Supports:
  1. Offline PEData.plf <GraphStructure> XML blobs (BOM + NUL-padded), linking
     step/transition names from IdentXmlPart and transition conditions from
     <FlgNet RefId="..."> (TrCoil) networks.
  2. SimaticML / TIA Openness <Graph> XML exports.
"""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from collections import deque
from dataclasses import dataclass, field
from typing import Any

from .limits import parse_xml_safe


def _local_tag(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _is_truthy(val: str | None) -> bool:
    return str(val or "").strip().lower() in ("true", "1", "yes")


def _clean_xml_text(raw: bytes | str) -> str:
    if isinstance(raw, bytes):
        text = raw.decode("utf-8", errors="replace")
    else:
        text = raw
    text = text.lstrip("\ufeff")
    if "\x00" in text:
        text = text.split("\x00", 1)[0]
    last_gt = text.rfind(">")
    if last_gt != -1:
        text = text[: last_gt + 1]
    return text.strip()


def _parse_blob_offset(source: str) -> int | None:
    m = re.search(r"BLOB@0x([0-9a-fA-F]+)", source or "")
    if not m:
        return None
    try:
        return int(m.group(1), 16)
    except ValueError:
        return None


@dataclass
class GraphAction:
    qualifier: str = "N"
    target: str = ""
    event: str = ""
    raw: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "qualifier": self.qualifier,
            "target": self.target,
            "event": self.event,
            "raw": self.raw,
        }


@dataclass
class GraphStep:
    number: int
    uid: str = ""
    ref_id: str = ""
    name: str = ""
    init: bool = False
    actions: list[GraphAction] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "uid": self.uid,
            "ref_id": self.ref_id,
            "name": self.name,
            "init": self.init,
            "actions": [a.to_dict() for a in self.actions],
        }


@dataclass
class GraphTransition:
    number: int
    uid: str = ""
    ref_id: str = ""
    name: str = ""
    condition: str = ""
    operands: list[str] = field(default_factory=list)
    network_index: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "uid": self.uid,
            "ref_id": self.ref_id,
            "name": self.name,
            "condition": self.condition,
            "operands": list(self.operands),
            "network_index": self.network_index,
        }


@dataclass
class GraphBranch:
    number: int
    branch_type: str
    cardinality: int = 2

    def to_dict(self) -> dict[str, Any]:
        return {
            "number": self.number,
            "type": self.branch_type,
            "cardinality": self.cardinality,
        }


@dataclass
class GraphConnection:
    from_kind: str
    from_no: int
    from_port: str = ""
    to_kind: str = ""
    to_no: int = 0
    to_port: str = ""
    link_type: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "from_kind": self.from_kind,
            "from_no": self.from_no,
            "from_port": self.from_port,
            "to_kind": self.to_kind,
            "to_no": self.to_no,
            "to_port": self.to_port,
            "link_type": self.link_type,
        }


_CMP_OPS: dict[str, str] = {
    "Eq": "==",
    "Ne": "<>",
    "Gt": ">",
    "Lt": "<",
    "Ge": ">=",
    "Le": "<=",
}


def synthesize_flgnet_condition(network: dict[str, Any]) -> tuple[str, list[str]]:
    """
    Synthesize a compact boolean condition string and unique operand list
    from a parsed <FlgNet> network dict (elements + wires).
    """
    elements: list[dict[str, Any]] = list(network.get("elements") or [])
    wires: list[dict[str, Any]] = list(network.get("wires") or [])
    by_uid: dict[str, dict[str, Any]] = {
        str(e.get("uid")): e for e in elements if e.get("uid") is not None
    }

    # Build incoming wire edges: target_uid -> list of (target_pin, source_kind, source_uid, source_pin)
    incoming: dict[str, list[tuple[str, str, str | None, str | None]]] = {}
    for w in wires:
        for link in w.get("pcon_links") or []:
            to_uid = str(link.get("to_uid") or "")
            incoming.setdefault(to_uid, []).append(
                (
                    str(link.get("to_pin") or ""),
                    "Part",
                    str(link.get("from_uid") or ""),
                    str(link.get("from_pin") or ""),
                )
            )
        for link in w.get("powerrail_links") or []:
            to_uid = str(link.get("to_uid") or "")
            incoming.setdefault(to_uid, []).append(
                (str(link.get("to_pin") or ""), "Powerrail", None, None)
            )
        if w.get("kind") == "PCon->PCon":
            to_uid = str(w.get("to_uid") or "")
            incoming.setdefault(to_uid, []).append(
                (
                    str(w.get("to_pin") or ""),
                    "Part",
                    str(w.get("from_uid") or ""),
                    str(w.get("from_pin") or ""),
                )
            )
        elif w.get("kind") == "Powerrail->PCon":
            to_uid = str(w.get("to_uid") or "")
            incoming.setdefault(to_uid, []).append(
                (str(w.get("to_pin") or ""), "Powerrail", None, None)
            )

    memo: dict[str, str] = {}
    visiting: set[str] = set()

    def _expr_for_part(uid: str) -> str:
        if uid in memo:
            return memo[uid]
        if uid in visiting:
            return ""
        visiting.add(uid)
        el = by_uid.get(uid) or {}
        name = str(el.get("name") or "")
        pins: dict[str, str] = el.get("pins") or {}
        neg_pins: set[str] = set(el.get("negated_pins") or [])
        is_neg = bool(el.get("negated")) or ("operand" in neg_pins)

        # Find input expressions wired into 'in' or 'in1'/'in2'
        in_edges = incoming.get(uid, [])
        in_exprs: list[str] = []
        for tpin, skind, suid, _spin in in_edges:
            if tpin in ("operand", "pre", ""):
                continue
            if skind == "Part" and suid and suid != uid:
                sub = _expr_for_part(suid)
                if sub:
                    if tpin in neg_pins and not sub.startswith("NOT "):
                        sub = f"NOT ({sub})" if " " in sub else f"NOT {sub}"
                    in_exprs.append(sub)

        if len(in_exprs) > 1:
            prefix_expr = "(" + " OR ".join(dict.fromkeys(in_exprs)) + ")"
        elif len(in_exprs) == 1:
            prefix_expr = in_exprs[0]
        else:
            prefix_expr = ""

        own_expr = ""
        if name == "Contact":
            op = str(pins.get("operand") or "").strip()
            if op:
                own_expr = f"NOT {op}" if is_neg else op
        elif name == "Not":
            own_expr = f"NOT ({prefix_expr})" if prefix_expr else "NOT"
            prefix_expr = ""
        elif name in ("O", "Or"):
            parts = []
            for tpin, skind, suid, _ in in_edges:
                if skind == "Part" and suid:
                    s = _expr_for_part(suid)
                    if s:
                        parts.append(s)
            own_expr = "(" + " OR ".join(dict.fromkeys(parts)) + ")" if parts else ""
            prefix_expr = ""
        elif name in _CMP_OPS:
            in1 = str(pins.get("in1") or "?").strip()
            in2 = str(pins.get("in2") or "?").strip()
            own_expr = f"({in1} {_CMP_OPS[name]} {in2})"
        elif name in ("PContact", "NContact", "PBox", "NBox"):
            op = str(pins.get("operand") or "").strip()
            tag = "P_TRIG" if name.startswith("P") else "N_TRIG"
            own_expr = f"{tag}({op})" if op else tag
        elif name in ("TrCoil", "Coil", "SCoil", "RCoil"):
            op = str(pins.get("operand") or "").strip()
            own_expr = op if (op and name != "TrCoil") else ""
        else:
            op = str(pins.get("operand") or "").strip()
            if op:
                own_expr = f"{name}({op})" if name else op

        if prefix_expr and own_expr:
            res = f"{prefix_expr} AND {own_expr}"
        else:
            res = prefix_expr or own_expr

        visiting.discard(uid)
        memo[uid] = res
        return res

    # Prefer TrCoil as root sink
    tr_coils = [e for e in elements if e.get("name") == "TrCoil"]
    expr = ""
    if tr_coils and tr_coils[0].get("uid") is not None:
        expr = _expr_for_part(str(tr_coils[0]["uid"]))
    elif elements:
        last_uid = elements[-1].get("uid")
        if last_uid is not None:
            expr = _expr_for_part(str(last_uid))

    # Strip outer redundant parens if single group
    if expr.startswith("(") and expr.endswith(")") and expr.count("(") == 1:
        expr = expr[1:-1]

    if tr_coils and not expr:
        expr = "TRUE"

    operands: list[str] = []
    seen_ops: set[str] = set()
    for op in network.get("operands") or []:
        sym = str(op.get("symbol") if isinstance(op, dict) else op).strip()
        if sym and not sym.startswith("<") and sym not in seen_ops:
            seen_ops.add(sym)
            operands.append(sym)
    if not operands:
        for el in elements:
            for val in (el.get("pins") or {}).values():
                s = str(val or "").strip()
                if s and s not in seen_ops:
                    seen_ops.add(s)
                    operands.append(s)

    return expr, operands


@dataclass
class GraphSequence:
    name: str
    block_id: str = ""
    source: str = ""
    steps: list[GraphStep] = field(default_factory=list)
    transitions: list[GraphTransition] = field(default_factory=list)
    branches: list[GraphBranch] = field(default_factory=list)
    connections: list[GraphConnection] = field(default_factory=list)
    chains: list[dict[str, Any]] = field(default_factory=list)
    version: str = ""
    add_info_net_id: str = ""
    ident_source: str = ""
    add_infos: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        jumps = sum(1 for c in self.connections if c.link_type.lower() == "jump")
        linked = sum(1 for t in self.transitions if t.condition or t.operands)
        out: dict[str, Any] = {
            "name": self.name,
            "block_id": self.block_id,
            "source": self.source,
            "step_count": len(self.steps),
            "transition_count": len(self.transitions),
            "branch_count": len(self.branches),
            "jump_count": jumps,
            "linked_conditions": linked,
            "steps": [s.to_dict() for s in self.steps],
            "transitions": [t.to_dict() for t in self.transitions],
            "branches": [b.to_dict() for b in self.branches],
            "connections": [c.to_dict() for c in self.connections],
            "chains": list(self.chains),
        }
        if self.version:
            out["version"] = self.version
        if self.add_info_net_id:
            out["add_info_net_id"] = self.add_info_net_id
        if self.ident_source:
            out["ident_source"] = self.ident_source
        if self.add_infos is not None:
            out["add_infos"] = dict(self.add_infos)
        return out

    def to_markdown(self) -> str:
        lines: list[str] = [
            f"# GRAPH Sequence: {self.name}",
            "",
            f"- **Block:** `{self.block_id or self.name}`",
            f"- **Source:** `{self.source or 'unknown'}`",
            (
                f"- **Steps:** {len(self.steps)} | **Transitions:** {len(self.transitions)} | "
                f"**Branches:** {len(self.branches)} | **Chains:** {len(self.chains)}"
            ),
            "",
        ]

        if self.steps:
            lines.extend(["## Steps", "", "| # | Name | Init | Actions |", "|---:|---|---|---|"])
            for s in self.steps:
                acts = ", ".join(
                    f"`{a.qualifier} {a.target}`".strip() for a in s.actions if a.target or a.raw
                ) or "—"
                init_mark = "YES" if s.init else ""
                lines.append(f"| {s.number} | `{s.name or f'S{s.number}'}` | {init_mark} | {acts} |")
            lines.append("")

        if self.transitions:
            lines.extend(["## Transitions", "", "| # | Name | Condition | Operands |", "|---:|---|---|---|"])
            for t in self.transitions:
                cond = f"`{t.condition}`" if t.condition else "—"
                ops = ", ".join(f"`{o}`" for o in t.operands) if t.operands else "—"
                lines.append(f"| {t.number} | `{t.name or f'T{t.number}'}` | {cond} | {ops} |")
            lines.append("")

        if self.branches:
            lines.extend(["## Branches", "", "| # | Type | Cardinality |", "|---:|---|---:|"])
            for b in self.branches:
                lines.append(f"| {b.number} | `{b.branch_type}` | {b.cardinality} |")
            lines.append("")

        lines.extend(["## SFC Diagram", "", "```mermaid", "flowchart TD"])
        for s in self.steps:
            lbl = f"S{s.number}: {s.name}" if s.name and s.name != f"S{s.number}" else f"S{s.number}"
            lbl = lbl.replace('"', "'")
            if s.init:
                lines.append(f'  S{s.number}[["{lbl}"]]')
            else:
                lines.append(f'  S{s.number}["{lbl}"]')
        for t in self.transitions:
            lbl = f"T{t.number}: {t.condition or t.name}".replace('"', "'")
            lines.append(f'  T{t.number}{{"{lbl}"}}')
        for b in self.branches:
            lines.append(f'  B{b.number}(["{b.branch_type} #{b.number}"])')
        for c in self.connections:
            src = f"{c.from_kind[0]}{c.from_no}"
            dst = f"{c.to_kind[0]}{c.to_no}"
            if c.link_type.lower() == "jump":
                lines.append(f"  {src} -.->|Jump| {dst}")
            else:
                lines.append(f"  {src} --> {dst}")
        lines.extend(["```", ""])
        return "\n".join(lines)

    def to_svg(self) -> str:
        """Render a self-contained, zero-CDN ISA-101 SVG SFC diagram."""
        step_map = {s.number: s for s in self.steps}
        trans_map = {t.number: t for t in self.transitions}
        branch_map = {b.number: b for b in self.branches}

        def node_id(kind: str, no: int) -> str:
            return f"{kind[0]}{no}"

        # Build DAG adjacency excluding Jump links for level assignment
        adj: dict[str, list[str]] = {}
        indeg: dict[str, int] = {}
        all_nodes: list[str] = []
        seen_nodes: set[str] = set()

        def ensure_node(nid: str) -> None:
            if nid not in seen_nodes:
                seen_nodes.add(nid)
                all_nodes.append(nid)
                adj.setdefault(nid, [])
                indeg.setdefault(nid, 0)

        for s in self.steps:
            ensure_node(node_id("Step", s.number))
        for t in self.transitions:
            ensure_node(node_id("Transition", t.number))
        for b in self.branches:
            ensure_node(node_id("Branch", b.number))

        fwd_edges: list[tuple[str, str, GraphConnection]] = []
        jump_edges: list[tuple[str, str, GraphConnection]] = []
        for c in self.connections:
            u = node_id(c.from_kind, c.from_no)
            v = node_id(c.to_kind, c.to_no)
            ensure_node(u)
            ensure_node(v)
            if c.link_type.lower() == "jump":
                jump_edges.append((u, v, c))
            else:
                fwd_edges.append((u, v, c))
                adj[u].append(v)
                indeg[v] = indeg.get(v, 0) + 1

        # Kahn topological layering
        level: dict[str, int] = {}
        q: deque[str] = deque([n for n in all_nodes if indeg.get(n, 0) == 0])
        for n in q:
            level[n] = 0
        visited_topo: set[str] = set()
        while q:
            u = q.popleft()
            visited_topo.add(u)
            for v in adj.get(u, []):
                level[v] = max(level.get(v, 0), level[u] + 1)
                indeg[v] -= 1
                if indeg[v] <= 0:
                    q.append(v)
        for idx, n in enumerate(all_nodes):
            if n not in level:
                level[n] = idx

        # Group nodes by level
        by_level: dict[int, list[str]] = {}
        for n in all_nodes:
            by_level.setdefault(level[n], []).append(n)

        max_cols = max((len(v) for v in by_level.values()), default=1)
        max_lvl = max(by_level.keys(), default=0)

        col_w = 420
        row_h = 84
        pad_x = 60
        pad_y = 44
        jump_gutter = 34 * max(1, len(jump_edges)) + 140
        width = max(760, pad_x * 2 + max_cols * col_w + jump_gutter)
        height = max(260, pad_y * 2 + (max_lvl + 1) * row_h + (28 if jump_edges else 0))

        pos: dict[str, tuple[float, float]] = {}
        for lvl, nodes in sorted(by_level.items()):
            y = pad_y + lvl * row_h + 24
            span = (len(nodes) - 1) * col_w
            start_x = pad_x + (max_cols * col_w) / 2 - span / 2
            for ci, nid in enumerate(nodes):
                x = start_x + ci * col_w
                pos[nid] = (x, y)

        esc = html.escape
        parts: list[str] = [
            (
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
                f'width="{width}" height="{height}" style="max-width:100%;height:auto" '
                f'class="oz-graph-svg" role="img" aria-label="{esc(self.name)}">'
            ),
            "<defs>",
            (
                '<marker id="oz-arr" viewBox="0 0 10 10" refX="8" refY="5" '
                'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
                '<path d="M 0 1 L 10 5 L 0 9 z" class="oz-g-arrow" /></marker>'
            ),
            (
                '<marker id="oz-arr-jump" viewBox="0 0 10 10" refX="8" refY="5" '
                'markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
                '<path d="M 0 1 L 10 5 L 0 9 z" class="oz-g-jump-arrow" /></marker>'
            ),
            "</defs>",
            "<style>",
            ".oz-graph-svg { font-family: ui-monospace, \"Cascadia Code\", \"JetBrains Mono\", Consolas, monospace; }",
            ".oz-g-bg { fill: var(--svg-bg, #FFFFFF); }",
            ".oz-g-title { font-size: 13px; font-weight: 700; fill: var(--svg-var-lbl, #1E242B); }",
            ".oz-g-step { fill: var(--svg-box, #FFFFFF); stroke: var(--svg-box-stroke, #525D6B); stroke-width: 1.8; }",
            ".oz-g-step-init { fill: var(--svg-box, #FFFFFF); stroke: #2563EB; stroke-width: 2.0; }",
            ".oz-g-step-inner { fill: none; stroke: #2563EB; stroke-width: 1.2; }",
            ".oz-g-txt { font-size: 11.5px; font-weight: 600; fill: var(--svg-var-lbl, #1E242B); }",
            ".oz-g-txt-init { font-size: 11.5px; font-weight: 700; fill: var(--svg-var-lbl, #1E242B); }",
            ".oz-g-sub { font-size: 10.5px; font-weight: 500; fill: var(--svg-pin-lbl, #525D6B); }",
            ".oz-g-trans-bar { stroke: var(--svg-rail, #1E242B); stroke-width: 3; }",
            ".oz-g-trans-lbl { font-size: 10.5px; font-weight: 500; fill: var(--svg-pin-lbl, #525D6B); }",
            ".oz-g-rail { stroke: var(--svg-rail, #1E242B); stroke-width: 2.5; }",
            ".oz-g-rail-sim { stroke: var(--svg-rail, #1E242B); stroke-width: 1.8; }",
            ".oz-g-edge { fill: none; stroke: var(--svg-wire, #525D6B); stroke-width: 1.5; }",
            ".oz-g-jump { fill: none; stroke: var(--svg-pin-lbl, #525D6B); stroke-width: 1.5; }",
            ".oz-g-arrow { fill: var(--svg-wire, #525D6B); }",
            ".oz-g-jump-arrow { fill: var(--svg-pin-lbl, #525D6B); }",
            ".oz-g-act-box { fill: var(--svg-box, #FFFFFF); stroke: var(--svg-box-stroke, #525D6B); stroke-width: 1.2; }",
            ".oz-g-act-qual { fill: var(--svg-box-hdr, #E2E8F0); stroke: var(--svg-box-stroke, #525D6B); stroke-width: 1.2; }",
            ".oz-g-act-qtxt { font-size: 10.5px; font-weight: 600; fill: var(--svg-var-lbl, #1E242B); }",
            ".oz-g-act-txt { font-size: 10.5px; font-weight: 500; fill: var(--svg-var-lbl, #1E242B); }",
            "</style>",
            f'<rect x="0" y="0" width="{width}" height="{height}" rx="4" class="oz-g-bg" />',
        ]

        # Draw forward edges (implicit downward flow per IEC 61131-3 — no arrowheads)
        for u, v, _ in fwd_edges:
            x1, y1 = pos[u]
            x2, y2 = pos[v]
            y_start = y1 + (20 if u.startswith("S") else 6)
            y_end = y2 - (20 if v.startswith("S") else 6)
            if abs(x1 - x2) < 1:
                parts.append(
                    f'<line x1="{x1:.1f}" y1="{y_start:.1f}" x2="{x2:.1f}" y2="{y_end:.1f}" '
                    f'class="oz-g-edge" />'
                )
            else:
                mid_y = (y_start + y_end) / 2
                parts.append(
                    f'<path d="M {x1:.1f} {y_start:.1f} L {x1:.1f} {mid_y:.1f} '
                    f'L {x2:.1f} {mid_y:.1f} L {x2:.1f} {y_end:.1f}" '
                    f'class="oz-g-edge" />'
                )

        # Draw staggered solid jump loop-back edges on the right gutter (clear of attached action blocks)
        right_base = pad_x + max_cols * col_w + 90
        for ji, (u, v, _) in enumerate(jump_edges):
            x1, y1 = pos[u]
            x2, y2 = pos[v]
            rail_x = right_base + ji * 26
            if u.startswith("T"):
                exit_y = y1 + 20.0 + ji * 6.0
                parts.append(
                    f'<path d="M {x1:.1f} {y1 + 4:.1f} L {x1:.1f} {exit_y:.1f} '
                    f'L {rail_x:.1f} {exit_y:.1f} L {rail_x:.1f} {y2:.1f} L {x2 + 80:.1f} {y2:.1f}" '
                    f'class="oz-g-jump" marker-end="url(#oz-arr-jump)" />'
                )
            elif u.startswith("S"):
                parts.append(
                    f'<path d="M {x1 + 78:.1f} {y1:.1f} L {rail_x:.1f} {y1:.1f} '
                    f'L {rail_x:.1f} {y2:.1f} L {x2 + 80:.1f} {y2:.1f}" '
                    f'class="oz-g-jump" marker-end="url(#oz-arr-jump)" />'
                )
            else:
                exit_y = y1 + 20.0 + ji * 6.0
                parts.append(
                    f'<path d="M {x1:.1f} {y1:.1f} L {x1:.1f} {exit_y:.1f} '
                    f'L {rail_x:.1f} {exit_y:.1f} L {rail_x:.1f} {y2:.1f} L {x2 + 80:.1f} {y2:.1f}" '
                    f'class="oz-g-jump" marker-end="url(#oz-arr-jump)" />'
                )

        # Draw nodes
        for nid in all_nodes:
            x, y = pos[nid]
            kind = nid[0]
            no = int(nid[1:])
            if kind == "S":
                step = step_map.get(no)
                sname = step.name if step and step.name else f"S{no}"
                label = f"S{no}: {sname}" if sname != f"S{no}" else sname
                if len(label) > 22:
                    label = label[:20] + ".."
                w, h = 156, 38
                cls = "oz-g-step-init" if (step and step.init) else "oz-g-step"
                parts.append(
                    f'<rect x="{x - w/2:.1f}" y="{y - h/2:.1f}" width="{w}" height="{h}" '
                    f'rx="0" class="{cls}" />'
                )
                if step and step.init:
                    parts.append(
                        f'<rect x="{x - w/2 + 4:.1f}" y="{y - h/2 + 4:.1f}" width="{w - 8}" '
                        f'height="{h - 8}" rx="0" class="oz-g-step-inner" />'
                    )
                txt_cls = "oz-g-txt-init" if (step and step.init) else "oz-g-txt"
                parts.append(
                    f'<text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle" class="{txt_cls}">{esc(label)}</text>'
                )
                if step and step.actions:
                    act_x = x + w / 2 + 14.0
                    qual_w = 26.0
                    name_w = 132.0
                    row_ah = 22.0
                    max_rows_show = 3
                    shown = step.actions[:max_rows_show]
                    extra = len(step.actions) - len(shown)
                    total_ah = len(shown) * row_ah
                    act_top = y - total_ah / 2.0
                    parts.append(
                        f'<line x1="{x + w/2:.1f}" y1="{y:.1f}" x2="{act_x:.1f}" y2="{y:.1f}" '
                        f'class="oz-g-edge" />'
                    )
                    for ai, act in enumerate(shown):
                        ay = act_top + ai * row_ah
                        q_txt = (act.qualifier or "N").strip().upper()[:2]
                        a_txt = (act.target or act.raw or "").strip()
                        if ai == max_rows_show - 1 and extra > 0:
                            a_txt = f"+{extra} more"
                        elif len(a_txt) > 19:
                            a_txt = a_txt[:17] + ".."
                        parts.append(
                            f'<rect x="{act_x:.1f}" y="{ay:.1f}" width="{qual_w:.1f}" height="{row_ah:.1f}" '
                            f'rx="0" class="oz-g-act-qual" />'
                        )
                        parts.append(
                            f'<rect x="{act_x + qual_w:.1f}" y="{ay:.1f}" width="{name_w:.1f}" height="{row_ah:.1f}" '
                            f'rx="0" class="oz-g-act-box" />'
                        )
                        parts.append(
                            f'<text x="{act_x + qual_w / 2.0:.1f}" y="{ay + 14.5:.1f}" text-anchor="middle" '
                            f'class="oz-g-act-qtxt">{esc(q_txt)}</text>'
                        )
                        parts.append(
                            f'<text x="{act_x + qual_w + 6.0:.1f}" y="{ay + 14.5:.1f}" '
                            f'class="oz-g-act-txt">{esc(a_txt)}</text>'
                        )
            elif kind == "T":
                tr = trans_map.get(no)
                tname = tr.name if tr and tr.name else f"T{no}"
                cond = tr.condition if tr and tr.condition else ""
                lbl = f"T{no} {tname}: {cond}" if cond else f"T{no}: {tname}"
                if len(lbl) > 36:
                    lbl = lbl[:34] + ".."
                parts.append(
                    f'<line x1="{x - 24:.1f}" y1="{y:.1f}" x2="{x + 24:.1f}" y2="{y:.1f}" '
                    f'class="oz-g-trans-bar" />'
                )
                parts.append(
                    f'<text x="{x + 30:.1f}" y="{y + 4:.1f}" class="oz-g-trans-lbl">{esc(lbl)}</text>'
                )
            elif kind == "B":
                br = branch_map.get(no)
                btype = br.branch_type if br else "Alt"
                if btype.startswith("Sim"):
                    parts.append(
                        f'<line x1="{x - 70:.1f}" y1="{y - 3:.1f}" x2="{x + 70:.1f}" y2="{y - 3:.1f}" '
                        f'class="oz-g-rail-sim" />'
                    )
                    parts.append(
                        f'<line x1="{x - 70:.1f}" y1="{y + 3:.1f}" x2="{x + 70:.1f}" y2="{y + 3:.1f}" '
                        f'class="oz-g-rail-sim" />'
                    )
                else:
                    parts.append(
                        f'<line x1="{x - 70:.1f}" y1="{y:.1f}" x2="{x + 70:.1f}" y2="{y:.1f}" '
                        f'class="oz-g-rail" />'
                    )
                parts.append(
                    f'<text x="{x + 76:.1f}" y="{y + 4:.1f}" class="oz-g-sub">{esc(btype)} #{no}</text>'
                )

        parts.append("</svg>")
        return "\n".join(parts)


def _build_chains(
    steps: list[GraphStep],
    connections: list[GraphConnection],
) -> list[dict[str, Any]]:
    init_steps = [s.number for s in steps if s.init]
    if not init_steps and steps:
        init_steps = [steps[0].number]
    if not init_steps:
        return []

    adj: dict[tuple[str, int], list[tuple[str, int]]] = {}
    for c in connections:
        u = (c.from_kind, c.from_no)
        v = (c.to_kind, c.to_no)
        adj.setdefault(u, []).append(v)

    chains: list[dict[str, Any]] = []
    for idx, init_no in enumerate(init_steps, 1):
        seen: set[tuple[str, int]] = set()
        q: deque[tuple[str, int]] = deque([("Step", init_no)])
        c_steps: list[int] = []
        c_trans: list[int] = []
        while q:
            cur = q.popleft()
            if cur in seen:
                continue
            seen.add(cur)
            if cur[0] == "Step":
                c_steps.append(cur[1])
            elif cur[0] == "Transition":
                c_trans.append(cur[1])
            for nxt in adj.get(cur, []):
                if nxt not in seen:
                    q.append(nxt)
        chains.append(
            {
                "chain_index": idx,
                "initial_step": init_no,
                "steps": sorted(c_steps),
                "transitions": sorted(c_trans),
            }
        )
    return chains


def _pick_ident_source_for_sequence(
    step_refs: list[tuple[str, str]],
    trans_refs: list[tuple[str, str]],
    by_rid: dict[str, list[dict[str, Any]]],
) -> str | None:
    """Score IdentXmlPart sources by (UID, RID) overlap to isolate the matching GRAPH block."""
    scores: dict[str, int] = {}
    for uid, rid in step_refs + trans_refs:
        for entry in by_rid.get(rid, []):
            src = str(entry.get("source") or "")
            if not src:
                continue
            uids = entry.get("uids") or set()
            if uid and uid in uids:
                scores[src] = scores.get(src, 0) + 10
            elif "G7_" in str(entry.get("data_type") or ""):
                scores[src] = scores.get(src, 0) + 2
    if not scores:
        return None
    return max(scores.items(), key=lambda kv: kv[1])[0]


def _resolve_ident_name(
    rid: str,
    uid: str,
    preferred_source: str | None,
    by_rid: dict[str, list[dict[str, Any]]],
    fallback: str,
) -> str:
    entries = by_rid.get(rid, [])
    if not entries:
        return fallback

    def _rank(e: dict[str, Any]) -> tuple[int, int, int]:
        src_match = 1 if (preferred_source and e.get("source") == preferred_source) else 0
        uid_match = 1 if (uid and uid in (e.get("uids") or set())) else 0
        g7_match = 1 if "G7_" in str(e.get("data_type") or "") else 0
        return (src_match, uid_match, g7_match)

    best = max(entries, key=_rank)
    sym = str(best.get("symbol") or "").strip()
    if not sym or sym.startswith("<"):
        return fallback
    return sym


def _extract_flgnet_ref_id(raw_xml: str) -> str:
    m = re.search(r'<FlgNet\b[^>]*\bRefId="([^"]+)"', raw_xml or "")
    return m.group(1) if m else ""


def _resolve_graph_item_number(el: ET.Element, uid: str, idx: int, uid_base: int) -> int:
    """Resolve TIA GRAPH Step/Transition number from Number, No, or UId offset."""
    for attr in ("Number", "No"):
        raw = str(el.attrib.get(attr) or "").strip()
        if raw.isdigit() and int(raw) > 0:
            return int(raw)
    uid_clean = (uid or "").strip()
    if uid_clean.isdigit():
        uid_val = int(uid_clean)
        if uid_base <= uid_val < uid_base + 100000:
            return uid_val - uid_base
    return idx


def parse_graph_structure_xml(
    raw_xml: bytes | str,
    *,
    source: str = "",
    name: str = "",
    block_id: str = "",
    by_rid: dict[str, list[dict[str, Any]]] | None = None,
    networks: list[dict[str, Any]] | None = None,
) -> GraphSequence | None:
    """Parse an offline PEData.plf <GraphStructure> XML blob into a GraphSequence."""
    clean = _clean_xml_text(raw_xml)
    if "<GraphStructure" not in clean:
        return None
    try:
        root = parse_xml_safe(clean)
    except ET.ParseError:
        return None

    seq_el = root.find("Sequence")
    if seq_el is None:
        for ch in root:
            if _local_tag(ch.tag) == "Sequence":
                seq_el = ch
                break
    if seq_el is None:
        return None

    by_rid = by_rid or {}
    networks = networks or []

    raw_steps: list[tuple[int, str, str, bool]] = []
    raw_trans: list[tuple[int, str, str]] = []
    branches: list[GraphBranch] = []
    connections: list[GraphConnection] = []

    for ch in seq_el:
        tag = _local_tag(ch.tag)
        if tag == "Steps":
            for idx, st in enumerate(ch, 1):
                if _local_tag(st.tag) != "Step":
                    continue
                uid = str(st.attrib.get("UId") or "")
                rid = str(st.attrib.get("RefId") or "")
                no = _resolve_graph_item_number(st, uid, idx, 100000)
                raw_steps.append((no, uid, rid, _is_truthy(st.attrib.get("Init"))))
        elif tag == "Transitions":
            for idx, tr in enumerate(ch, 1):
                if _local_tag(tr.tag) != "Transition":
                    continue
                uid = str(tr.attrib.get("UId") or "")
                rid = str(tr.attrib.get("RefId") or "")
                no = _resolve_graph_item_number(tr, uid, idx, 200000)
                raw_trans.append((no, uid, rid))
        elif tag == "Branches":
            for idx, br in enumerate(ch, 1):
                if _local_tag(br.tag) != "Branch":
                    continue
                no = int(br.attrib["No"]) if str(br.attrib.get("No") or "").isdigit() else idx
                btype = str(br.attrib.get("Type") or "AltBegin")
                card = int(br.attrib["Cardinality"]) if str(br.attrib.get("Cardinality") or "").isdigit() else 2
                branches.append(GraphBranch(number=no, branch_type=btype, cardinality=card))
        elif tag == "Structure":
            for conn in ch:
                if _local_tag(conn.tag) != "Connection":
                    continue
                ends = list(conn)
                if len(ends) < 2:
                    continue
                src_el, dst_el = ends[0], ends[1]

                def _ref_info(el: ET.Element) -> tuple[str, int, str, str, str]:
                    t = _local_tag(el.tag)
                    kind = "Step" if "Step" in t else ("Transition" if "Transition" in t else "Branch")
                    no = int(el.attrib["No"]) if str(el.attrib.get("No") or "").isdigit() else 0
                    return (
                        kind,
                        no,
                        str(el.attrib.get("Out") or ""),
                        str(el.attrib.get("In") or ""),
                        str(el.attrib.get("LinkType") or ""),
                    )

                fk, fno, fout, _, _ = _ref_info(src_el)
                tk, tno, _, tin, ltype = _ref_info(dst_el)
                if fno and tno:
                    connections.append(
                        GraphConnection(
                            from_kind=fk,
                            from_no=fno,
                            from_port=fout,
                            to_kind=tk,
                            to_no=tno,
                            to_port=tin,
                            link_type=ltype,
                        )
                    )

    preferred_ident_src = _pick_ident_source_for_sequence(
        [(u, r) for _, u, r, _ in raw_steps],
        [(u, r) for _, u, r in raw_trans],
        by_rid,
    )

    steps = [
        GraphStep(
            number=no,
            uid=uid,
            ref_id=rid,
            name=_resolve_ident_name(rid, uid, preferred_ident_src, by_rid, f"S{no}"),
            init=is_init,
        )
        for no, uid, rid, is_init in raw_steps
    ]

    # Index TrCoil FlgNet networks by RefId for proximity matching
    gs_off = _parse_blob_offset(source)
    tr_by_ref: dict[str, list[dict[str, Any]]] = {}
    for nw in networks:
        rxml = str(nw.get("raw_xml") or "")
        if "TrCoil" not in rxml and not any(e.get("name") == "TrCoil" for e in (nw.get("elements") or [])):
            continue
        ref_id = _extract_flgnet_ref_id(rxml)
        if ref_id:
            tr_by_ref.setdefault(ref_id, []).append(nw)

    transitions: list[GraphTransition] = []
    for no, uid, rid in raw_trans:
        tname = _resolve_ident_name(rid, uid, preferred_ident_src, by_rid, f"T{no}")
        cond = ""
        ops: list[str] = []
        nw_idx: int | None = None
        candidates = tr_by_ref.get(rid, [])
        if candidates:
            if gs_off is not None:
                best_nw = min(
                    candidates,
                    key=lambda n: abs((_parse_blob_offset(str(n.get("source") or "")) or 0) - gs_off),
                )
            else:
                best_nw = candidates[0]
            cond, ops = synthesize_flgnet_condition(best_nw)
            nw_idx = best_nw.get("index")
        transitions.append(
            GraphTransition(
                number=no,
                uid=uid,
                ref_id=rid,
                name=tname,
                condition=cond,
                operands=ops,
                network_index=nw_idx,
            )
        )

    seq_name = name or (f"GRAPH ({source})" if source else "GRAPH_Sequence")
    return GraphSequence(
        name=seq_name,
        block_id=block_id or seq_name,
        source=source,
        steps=steps,
        transitions=transitions,
        branches=branches,
        connections=connections,
        chains=_build_chains(steps, connections),
        version=str(root.attrib.get("Version") or ""),
        add_info_net_id=str(root.attrib.get("AddInfoNetId") or ""),
        ident_source=str(preferred_ident_src or ""),
    )


def parse_graph_add_infos_xml(xml_text: bytes | str) -> dict[str, Any]:
    """Parse a companion PEData.plf <AddInfos> XML blob into metadata."""
    clean = _clean_xml_text(xml_text)
    if "<AddInfos" not in clean:
        return {}
    try:
        root = parse_xml_safe(clean)
    except ET.ParseError:
        return {}
    if _local_tag(root.tag) != "AddInfos":
        return {}

    version = str(root.attrib.get("Version") or "")
    ext_ref = ""
    ext_uid = ""
    has_external_jumps = False
    has_additional_texts = False
    categories: list[dict[str, str]] = []
    alarm_groups: dict[str, dict[str, str]] = {}

    _alarm_tags = {
        "InterlockCategory": ("interlock", "category"),
        "InterlockSubcategory1": ("interlock", "subcategory1"),
        "InterlockSubcategory2": ("interlock", "subcategory2"),
        "SupervisionCategory": ("supervision", "category"),
        "SupervisionSubcategory1": ("supervision", "subcategory1"),
        "SupervisionSubcategory2": ("supervision", "subcategory2"),
        "WarningCategory": ("warning", "category"),
        "WarningSubcategory1": ("warning", "subcategory1"),
        "WarningSubcategory2": ("warning", "subcategory2"),
    }

    for el in root.iter():
        tag = _local_tag(el.tag)
        if tag == "ExtensionBlock":
            ext_ref = str(el.attrib.get("RefId") or "")
            ext_uid = str(el.attrib.get("UId") or "")
        elif tag == "ExternalJumps":
            has_external_jumps = bool(list(el) or (el.text or "").strip())
        elif tag == "AdditionalTexts":
            has_additional_texts = bool(list(el) or (el.text or "").strip())
        elif tag == "Category":
            enabler_ref = ""
            enabler_uid = ""
            display_class = ""
            for ch in el:
                ctag = _local_tag(ch.tag)
                if ctag == "EnablerOperand":
                    enabler_ref = str(ch.attrib.get("RefId") or "")
                    enabler_uid = str(ch.attrib.get("UId") or "")
                elif ctag == "DisplayClass":
                    display_class = (ch.text or "").strip()
            categories.append(
                {
                    "index": str(el.attrib.get("Index") or ""),
                    "enabler_ref_id": enabler_ref,
                    "enabler_uid": enabler_uid,
                    "display_class": display_class,
                }
            )
        elif tag in _alarm_tags:
            grp, key = _alarm_tags[tag]
            val = (el.text or "").strip()
            if val:
                alarm_groups.setdefault(grp, {})[key] = val

    alarming: dict[str, Any] = {}
    if categories:
        alarming["categories"] = categories
    for grp, vals in alarm_groups.items():
        alarming[grp] = vals

    result: dict[str, Any] = {
        "version": version,
        "extension_block_ref": ext_ref,
        "extension_block_uid": ext_uid,
        "has_external_jumps": has_external_jumps,
        "has_additional_texts": has_additional_texts,
    }
    if alarming:
        result["alarming"] = alarming
    return result


def extract_graph_sequences_from_sources(
    sources: list[tuple[str, bytes]],
    *,
    by_rid: dict[str, list[dict[str, Any]]] | None = None,
    networks: list[dict[str, Any]] | None = None,
) -> list[GraphSequence]:
    """Extract all <GraphStructure> sequences from PEData.plf blob sources."""
    sequences: list[GraphSequence] = []
    seq_num = 0
    for idx, (src_name, buf) in enumerate(sources):
        if b"<GraphStructure" not in buf:
            continue
        seq_num += 1
        seq = parse_graph_structure_xml(
            buf,
            source=src_name,
            name=f"GRAPH_{seq_num}",
            block_id=f"GRAPH_{seq_num}",
            by_rid=by_rid,
            networks=networks,
        )
        if seq is not None and (seq.steps or seq.transitions):
            for dist in (1, 2, 3):
                found = False
                for delta in (dist, -dist):
                    j = idx + delta
                    if 0 <= j < len(sources) and b"<AddInfos" in sources[j][1]:
                        parsed_ai = parse_graph_add_infos_xml(sources[j][1])
                        if parsed_ai:
                            seq.add_infos = parsed_ai
                            found = True
                            break
                if found:
                    break
            sequences.append(seq)
    return sequences


def _parse_simaticml_flgnet_condition(flgnet_el: ET.Element) -> tuple[str, list[str]]:
    """Synthesize condition + operands from an inline SimaticML <FlgNet> inside <Transition>."""
    accesses: dict[str, str] = {}
    parts: dict[str, dict[str, Any]] = {}
    wires: list[list[tuple[str, str, str]]] = []

    for el in flgnet_el.iter():
        t = _local_tag(el.tag)
        if t == "Access":
            uid = el.attrib.get("UId")
            if uid:
                comps = [
                    c.attrib["Name"]
                    for c in el.iter()
                    if _local_tag(c.tag) == "Component" and c.attrib.get("Name")
                ]
                if comps:
                    accesses[uid] = ".".join(comps)
                else:
                    cv = next(
                        (c.text.strip() for c in el.iter() if _local_tag(c.tag) == "ConstantValue" and c.text),
                        "",
                    )
                    if cv:
                        accesses[uid] = cv
        elif t == "Part":
            uid = el.attrib.get("UId")
            if uid:
                neg = any(_local_tag(c.tag) == "Negated" for c in el)
                parts[uid] = {"uid": uid, "name": el.attrib.get("Name", ""), "negated": neg}
        elif t == "Wire":
            conns: list[tuple[str, str, str]] = []
            for ch in el:
                ct = _local_tag(ch.tag)
                if ct in ("NameCon", "IdentCon"):
                    conns.append((ct, ch.attrib.get("UId", ""), ch.attrib.get("Name", "")))
                elif ct == "Powerrail":
                    conns.append(("Powerrail", "", ""))
            if conns:
                wires.append(conns)

    # Map access UID -> part UID via IdentCon -> NameCon(operand)
    part_operands: dict[str, str] = {}
    in_links: dict[str, list[str]] = {}
    for conns in wires:
        ident = next((u for k, u, _ in conns if k == "IdentCon"), None)
        if ident and ident in accesses:
            for k, u, pin in conns:
                if k == "NameCon" and pin == "operand":
                    part_operands[u] = accesses[ident]
            continue
        out_part = next((u for k, u, pin in conns if k == "NameCon" and pin == "out"), None)
        if out_part:
            for k, u, pin in conns:
                if k == "NameCon" and u != out_part and pin != "operand":
                    in_links.setdefault(u, []).append(out_part)

    # Build simple readable expression
    exprs: list[str] = []
    ops: list[str] = []
    seen: set[str] = set()
    for uid, pinfo in parts.items():
        if pinfo["name"] in ("TrCoil", "Coil"):
            continue
        op = part_operands.get(uid, "")
        if op:
            if op not in seen:
                seen.add(op)
                ops.append(op)
            exprs.append(f"NOT {op}" if pinfo["negated"] else op)
    return " AND ".join(exprs), ops


def parse_simaticml_graph(
    graph_el: ET.Element,
    *,
    block_name: str,
    source: str = "",
) -> GraphSequence | None:
    """Parse a SimaticML <Graph> element into a GraphSequence."""
    seq_el = None
    for ch in graph_el.iter():
        if _local_tag(ch.tag) == "Sequence":
            seq_el = ch
            break
    if seq_el is None:
        return None

    steps: list[GraphStep] = []
    transitions: list[GraphTransition] = []
    branches: list[GraphBranch] = []
    connections: list[GraphConnection] = []

    for ch in seq_el:
        tag = _local_tag(ch.tag)
        if tag == "Steps":
            for idx, st in enumerate(ch, 1):
                if _local_tag(st.tag) != "Step":
                    continue
                uid = str(st.attrib.get("UId") or "")
                no = _resolve_graph_item_number(st, uid, idx, 100000)
                sname = str(st.attrib.get("Name") or f"S{no}")
                is_init = _is_truthy(st.attrib.get("Init"))
                actions: list[GraphAction] = []
                for sub in st.iter():
                    if _local_tag(sub.tag) == "Action":
                        qual = str(sub.attrib.get("Qualifier") or "N")
                        event = str(sub.attrib.get("Event") or "")
                        tgt = str(sub.attrib.get("Target") or sub.attrib.get("Operand") or "")
                        if not tgt:
                            comps = [
                                c.attrib["Name"]
                                for c in sub.iter()
                                if _local_tag(c.tag) == "Component" and c.attrib.get("Name")
                            ]
                            tgt = ".".join(comps)
                        actions.append(GraphAction(qualifier=qual, target=tgt, event=event))
                steps.append(
                    GraphStep(
                        number=no,
                        uid=uid,
                        ref_id=str(st.attrib.get("RefId") or ""),
                        name=sname,
                        init=is_init,
                        actions=actions,
                    )
                )
        elif tag == "Transitions":
            for idx, tr in enumerate(ch, 1):
                if _local_tag(tr.tag) != "Transition":
                    continue
                uid = str(tr.attrib.get("UId") or "")
                no = _resolve_graph_item_number(tr, uid, idx, 200000)
                tname = str(tr.attrib.get("Name") or f"T{no}")
                cond = ""
                ops: list[str] = []
                for sub in tr.iter():
                    if _local_tag(sub.tag) == "FlgNet":
                        cond, ops = _parse_simaticml_flgnet_condition(sub)
                        break
                transitions.append(
                    GraphTransition(
                        number=no,
                        uid=str(tr.attrib.get("UId") or ""),
                        ref_id=str(tr.attrib.get("RefId") or ""),
                        name=tname,
                        condition=cond,
                        operands=ops,
                    )
                )
        elif tag == "Branches":
            for idx, br in enumerate(ch, 1):
                if _local_tag(br.tag) != "Branch":
                    continue
                no = int(br.attrib["No"] if "No" in br.attrib else br.attrib.get("Number", idx))
                btype = str(br.attrib.get("Type") or "AltBegin")
                card = int(br.attrib["Cardinality"]) if str(br.attrib.get("Cardinality") or "").isdigit() else 2
                branches.append(GraphBranch(number=no, branch_type=btype, cardinality=card))
        elif tag in ("Connections", "Structure"):
            for conn in ch:
                if _local_tag(conn.tag) != "Connection":
                    continue
                ends = list(conn)
                if len(ends) < 2:
                    continue
                def _ref(el: ET.Element) -> tuple[str, int, str, str, str]:
                    t = _local_tag(el.tag)
                    kind = "Step" if "Step" in t else ("Transition" if "Transition" in t else "Branch")
                    raw_no = el.attrib.get("No") or el.attrib.get("Number") or "0"
                    no = int(raw_no) if str(raw_no).isdigit() else 0
                    return (
                        kind,
                        no,
                        str(el.attrib.get("Out") or ""),
                        str(el.attrib.get("In") or ""),
                        str(el.attrib.get("LinkType") or ""),
                    )

                fk, fno, fout, _, _ = _ref(ends[0])
                tk, tno, _, tin, ltype = _ref(ends[1])
                if fno and tno:
                    connections.append(
                        GraphConnection(
                            from_kind=fk,
                            from_no=fno,
                            from_port=fout,
                            to_kind=tk,
                            to_no=tno,
                            to_port=tin,
                            link_type=ltype,
                        )
                    )

    return GraphSequence(
        name=block_name,
        block_id=block_name,
        source=source,
        steps=steps,
        transitions=transitions,
        branches=branches,
        connections=connections,
        chains=_build_chains(steps, connections),
    )


def graph_sequence_from_dict(data: dict[str, Any]) -> GraphSequence:
    """Reconstruct a GraphSequence from a serialized dict in project['graph_blocks']."""
    steps = [
        GraphStep(
            number=int(s.get("number") or 0),
            uid=str(s.get("uid") or ""),
            ref_id=str(s.get("ref_id") or ""),
            name=str(s.get("name") or ""),
            init=bool(s.get("init")),
            actions=[
                GraphAction(
                    qualifier=str(a.get("qualifier") or "N"),
                    target=str(a.get("target") or ""),
                    event=str(a.get("event") or ""),
                    raw=str(a.get("raw") or ""),
                )
                for a in (s.get("actions") or [])
            ],
        )
        for s in (data.get("steps") or [])
    ]
    transitions = [
        GraphTransition(
            number=int(t.get("number") or 0),
            uid=str(t.get("uid") or ""),
            ref_id=str(t.get("ref_id") or ""),
            name=str(t.get("name") or ""),
            condition=str(t.get("condition") or ""),
            operands=list(t.get("operands") or []),
            network_index=t.get("network_index"),
        )
        for t in (data.get("transitions") or [])
    ]
    branches = [
        GraphBranch(
            number=int(b.get("number") or 0),
            branch_type=str(b.get("type") or "AltBegin"),
            cardinality=int(b.get("cardinality") or 2),
        )
        for b in (data.get("branches") or [])
    ]
    connections = [
        GraphConnection(
            from_kind=str(c.get("from_kind") or "Step"),
            from_no=int(c.get("from_no") or 0),
            from_port=str(c.get("from_port") or ""),
            to_kind=str(c.get("to_kind") or "Transition"),
            to_no=int(c.get("to_no") or 0),
            to_port=str(c.get("to_port") or ""),
            link_type=str(c.get("link_type") or ""),
        )
        for c in (data.get("connections") or [])
    ]
    raw_add_infos = data.get("add_infos")
    return GraphSequence(
        name=str(data.get("name") or "GRAPH"),
        block_id=str(data.get("block_id") or ""),
        source=str(data.get("source") or ""),
        steps=steps,
        transitions=transitions,
        branches=branches,
        connections=connections,
        chains=list(data.get("chains") or _build_chains(steps, connections)),
        version=str(data.get("version") or ""),
        add_info_net_id=str(data.get("add_info_net_id") or ""),
        ident_source=str(data.get("ident_source") or ""),
        add_infos=dict(raw_add_infos) if isinstance(raw_add_infos, dict) else None,
    )
