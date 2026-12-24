"""
html_dossier.py — Zero-dependency, single-file ISA-101 interactive HTML dossier
for extracted open-zap TIA Portal projects.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from typing import Any

from .linter import lint_project
from .plcopen import export_plcopen_xml
from .svg_renderer import render_network_svg
from .sysmac_migration import generate_sysmac_migration
from .xref import build_xref


_STYLE_TAG_RE = re.compile(r"(<style[^>]*>)(.*?)(</style>)", re.S | re.I)
_CDATA_RE = re.compile(r"^\s*<!\[CDATA\[(.*?)\]\]>\s*$", re.S)


def _scope_inline_svg_styles(svg_text: str, scope_selector: str) -> str:
    """Prefix CSS selectors inside inline SVG <style> blocks with `scope_selector`."""

    def _prefix_block(css_text: str) -> str:
        out_lines: list[str] = []
        for raw_line in css_text.splitlines():
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("@") or "{" not in raw_line:
                out_lines.append(raw_line)
                continue
            selector_part, rest = raw_line.split("{", 1)
            selectors = [s.strip() for s in selector_part.split(",") if s.strip()]
            if not selectors:
                out_lines.append(raw_line)
                continue
            scoped = ", ".join(
                s if s.startswith(scope_selector) else f"{scope_selector} {s}"
                for s in selectors
            )
            out_lines.append(f"  {scoped} {{{rest}")
        return "\n".join(out_lines)

    def _replace_style(match: re.Match[str]) -> str:
        open_tag, body, close_tag = match.group(1), match.group(2), match.group(3)
        cdata_match = _CDATA_RE.match(body)
        if cdata_match:
            body = cdata_match.group(1)
        scoped_css = _prefix_block(body)
        return f"{open_tag}\n{scoped_css}\n{close_tag}"

    return _STYLE_TAG_RE.sub(_replace_style, svg_text)


def _format_xref_loc(rec: dict[str, Any], prefix: str) -> str:
    if rec.get("source") == "scl" or rec.get("network_index") is None:
        title = rec.get("block_title")
        bidx = rec.get("block_index")
        line = rec.get("line")
        head = f"SCL:{title}" if title else f"SCL#{bidx or '?'}"
        if line is not None:
            head += f":L{line}"
        return f"{prefix}:{head}"
    idx = rec.get("network_index")
    lbl = f"NW{idx:02d}" if isinstance(idx, int) else "NW?"
    return f"{prefix}:{lbl} ({rec.get('element', '')}.{rec.get('pin', '')})"


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _severity_badge(severity: str) -> tuple[str, str, str]:
    sev = (severity or "INFO").upper()
    if sev == "ERROR":
        return "sev-error", "!", "ERROR"
    if sev == "WARNING":
        return "sev-warn", "▲", "WARNING"
    return "sev-info", "◆", "INFO"


def render_html_dossier(project: dict[str, Any], *, theme: str = "light") -> str:
    """
    Render a self-contained ISA-101 interactive HTML dossier for `project`.
    Contains zero external CDN, font, stylesheet, or script URLs.
    """
    initial_theme = "dark" if (theme or "light").strip().lower() == "dark" else "light"
    proj_name = str(project.get("project_name") or "ExtractedProject")
    tia_ver = str((project.get("metadata") or {}).get("tia_version") or "Unknown")
    networks: list[dict[str, Any]] = list(project.get("networks") or [])
    scl_blocks: list[dict[str, Any]] = list(project.get("scl_blocks") or [])

    xref = build_xref(project)
    symbols_map: dict[str, dict[str, Any]] = xref.get("symbols") or {}
    findings = lint_project(project)
    sysmac_files = generate_sysmac_migration(project)
    plcopen_xml = export_plcopen_xml(project)

    err_count = sum(1 for f in findings if f.get("severity") == "ERROR")
    warn_count = sum(1 for f in findings if f.get("severity") == "WARNING")
    info_count = sum(1 for f in findings if f.get("severity") == "INFO")

    # Map network_index -> list of symbols touched (for ladder highlighting)
    nw_symbols: dict[Any, list[str]] = {}
    for sym, info in symbols_map.items():
        for rec in (info.get("reads") or []) + (info.get("writes") or []):
            idx = rec.get("network_index")
            nw_symbols.setdefault(idx, [])
            if sym not in nw_symbols[idx]:
                nw_symbols[idx].append(sym)

    # Build Ladder tab network cards
    ladder_cards: list[str] = []
    for nw in networks:
        idx = nw.get("index")
        nid = nw.get("nid") or ""
        nw_label = f"NW{idx:02d}" if isinstance(idx, int) else f"NW{idx or '?'}"
        syms = nw_symbols.get(idx, [])
        syms_json = _esc(json.dumps(syms))
        syms_lower = _esc(" ".join(s.lower() for s in syms))
        nw_findings = [f for f in findings if f.get("network_index") == idx]
        badge_html = ""
        for nf in nw_findings:
            cls, glyph, label = _severity_badge(nf.get("severity", "INFO"))
            badge_html += f'<span class="badge {cls}" title="{_esc(nf.get("message", ""))}">{glyph} {_esc(nf.get("rule_id", label))}</span>'

        chips_html = "".join(
            f'<button type="button" class="sym-chip" data-sym="{_esc(s)}">{_esc(s)}</button>'
            for s in syms[:16]
        )
        if len(syms) > 16:
            chips_html += f'<span class="muted">+{len(syms) - 16} more</span>'

        svg_light = _scope_inline_svg_styles(render_network_svg(nw, theme="light"), ".svg-light")
        svg_dark = _scope_inline_svg_styles(render_network_svg(nw, theme="dark"), ".svg-dark")

        ladder_cards.append(
            f"""
            <article class="card nw-card" id="nw-{_esc(idx)}" data-nw-index="{_esc(idx)}" data-nid="{_esc(nid)}" data-symbols="{syms_json}" data-search="{_esc(nw_label.lower())} nid:{_esc(str(nid).lower())} {syms_lower}">
              <div class="nw-head">
                <div class="nw-title-row">
                  <span class="nw-id">{_esc(nw_label)}</span>
                  <span class="nw-nid">NID: {_esc(nid or "-")}</span>
                  <span class="nw-lang">{_esc(nw.get("language") or "LAD")}</span>
                  {badge_html}
                </div>
                <div class="nw-chips">{chips_html}</div>
              </div>
              <div class="nw-svg-wrap">
                <div class="svg-slot svg-light">{svg_light}</div>
                <div class="svg-slot svg-dark">{svg_dark}</div>
              </div>
            </article>"""
        )

    if not ladder_cards:
        ladder_cards.append('<div class="card empty">No LAD networks extracted.</div>')

    # Build XRef tab rows
    xref_rows: list[str] = []
    for sym, info in symbols_map.items():
        reads = info.get("reads") or []
        writes = info.get("writes") or []
        cls = str(info.get("classification") or "")
        loc_parts: list[str] = []
        for r in reads:
            loc_parts.append(_format_xref_loc(r, "R"))
        for w in writes:
            loc_parts.append(_format_xref_loc(w, "W"))
        loc_str = ", ".join(loc_parts) or "-"
        class_badge = (
            f'<span class="badge sev-warn">▲ write_only</span>'
            if cls == "write_only"
            else (
                f'<span class="badge sev-info">◆ read_only</span>'
                if cls == "read_only"
                else '<span class="badge badge-neutral">internal</span>'
            )
        )
        xref_rows.append(
            f"""
            <tr class="xref-row" data-sym="{_esc(sym)}" data-class="{_esc(cls)}" data-search="{_esc(sym.lower())} {_esc(cls.lower())} {_esc(loc_str.lower())}">
              <td><button type="button" class="sym-link" data-sym="{_esc(sym)}">{_esc(sym)}</button></td>
              <td>{class_badge}</td>
              <td class="num">{len(reads)}</td>
              <td class="num">{len(writes)}</td>
              <td class="mono small">{_esc(loc_str)}</td>
            </tr>"""
        )

    if not xref_rows:
        xref_rows.append('<tr><td colspan="5" class="empty">No non-literal symbols extracted.</td></tr>')

    # Build Lint tab rows
    lint_rows: list[str] = []
    for f in findings:
        cls, glyph, _ = _severity_badge(f.get("severity", "INFO"))
        nw_idx = f.get("network_index")
        if isinstance(nw_idx, int):
            nw_lbl = f"NW{nw_idx:02d}"
            loc_btn = f'<button type="button" class="nw-jump" data-nw="{_esc(nw_idx)}">{_esc(nw_lbl)}</button>'
        elif f.get("source") == "scl" or f.get("block_title") or f.get("block_index") is not None:
            bidx = f.get("block_index")
            title = f.get("block_title")
            line = f.get("line")
            nw_lbl = f"SCL:{title}" if title else f"SCL#{bidx or '?'}"
            if line is not None:
                nw_lbl += f":L{line}"
            loc_btn = f'<button type="button" class="scl-jump" data-scl-block="{_esc(bidx or 1)}">{_esc(nw_lbl)}</button>'
        else:
            nw_lbl = "NW?"
            loc_btn = f'<button type="button" class="nw-jump" data-nw="">{_esc(nw_lbl)}</button>'
        lint_rows.append(
            f"""
            <tr class="lint-row" data-search="{_esc(str(f.get('rule_id', '')).lower())} {_esc(str(f.get('symbol', '')).lower())} {_esc(str(f.get('message', '')).lower())}">
              <td><span class="badge {cls}">{glyph} {_esc(f.get("severity"))}</span></td>
              <td class="mono">{_esc(f.get("rule_id"))}</td>
              <td>{loc_btn}</td>
              <td class="mono">{_esc(f.get("symbol"))}</td>
              <td>{_esc(f.get("message"))}</td>
            </tr>"""
        )

    if not lint_rows:
        lint_rows.append('<tr><td colspan="5" class="empty">0 lint findings.</td></tr>')

    # Hardware & TOs
    hw_list = list(project.get("hardware_mlfbs") or [])
    to_obj = project.get("technology_objects") or {}
    to_instances = list(to_obj.get("instances") or [])
    to_types = list(to_obj.get("types") or [])
    hmi_obj = project.get("hmi_inventory") or {}
    hmi_screens = list(hmi_obj.get("screens") or [])
    hmi_widgets = list(hmi_obj.get("widgets") or [])

    hw_html = "".join(f"<li><code>{_esc(m)}</code></li>" for m in hw_list) or '<li class="muted">None detected</li>'
    to_inst_html = "".join(f"<li><code>{_esc(t)}</code></li>" for t in to_instances) or '<li class="muted">None detected</li>'
    to_type_html = "".join(f"<li><code>{_esc(t)}</code></li>" for t in to_types) or '<li class="muted">None detected</li>'
    hmi_html = "".join(f"<li><code>{_esc(s)}</code></li>" for s in hmi_screens) or '<li class="muted">None detected</li>'

    # Sysmac Migration sub-tabs
    sysmac_order = [
        ("sysmac_program.st", "sysmac_program.st"),
        ("sysmac_ladder_guide.md", "sysmac_ladder_guide.md"),
        ("global_variables.csv", "global_variables.csv"),
        ("local_variables.csv", "local_variables.csv"),
        ("migration_checklist.md", "migration_checklist.md"),
    ]
    sysmac_btns: list[str] = []
    sysmac_panels: list[str] = []
    for i, (fname, label) in enumerate(sysmac_order):
        active_cls = " active" if i == 0 else ""
        content = sysmac_files.get(fname, "")
        panel_id = f"sysmac-{i}"
        sysmac_btns.append(
            f'<button type="button" class="subtab-btn{active_cls}" data-subtab="{panel_id}">{_esc(label)}</button>'
        )
        sysmac_panels.append(
            f"""
            <div class="subtab-panel{active_cls}" id="{panel_id}">
              <div class="code-toolbar">
                <span class="mono small">{_esc(label)}</span>
                <button type="button" class="btn copy-btn" data-copy-target="{panel_id}-code">Copy</button>
              </div>
              <pre class="code-box" id="{panel_id}-code">{_esc(content)}</pre>
            </div>"""
        )

    known_symbols_json = json.dumps(list(symbols_map.keys()))

    # Build SCL Blocks tab panels
    scl_panels: list[str] = []
    for i, blk in enumerate(scl_blocks, start=1):
        bname = str(blk.get("name") or blk.get("inferred_name") or f"SCL_Block_{i:02d}")
        code = str(blk.get("code") or "")
        code_id = f"scl-block-{i}-code"
        scl_panels.append(
            f"""
            <article class="card" id="scl-block-{i}">
              <div class="code-toolbar">
                <span class="mono small"><strong>{_esc(bname)}</strong> &middot; {_esc(blk.get("source") or "?")} &middot; {blk.get("line_count", 0)} lines</span>
                <button type="button" class="btn copy-btn" data-copy-target="{code_id}">Copy</button>
              </div>
              <pre class="code-box" id="{code_id}">{_esc(code)}</pre>
            </article>"""
        )
    if not scl_panels:
        scl_panels.append('<div class="card empty">No SCL blocks extracted.</div>')

    return f"""<!DOCTYPE html>
<html lang="en" data-theme="{initial_theme}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(proj_name)} — open-zap ISA-101 Dossier</title>
<style>
  :root, [data-theme="light"] {{
    --bg-canvas: #ECEEF2;
    --bg-surface: #F7F8FA;
    --bg-elevated: #FFFFFF;
    --ink-primary: #1E242B;
    --ink-secondary: #525D6B;
    --border: #CFD5DE;
    --accent-error: #DC2626;
    --accent-error-bg: #FEE2E2;
    --accent-warn: #D97706;
    --accent-warn-bg: #FEF3C7;
    --accent-info: #0369A1;
    --accent-info-bg: #E0F2FE;
    --accent-active: #2563EB;
    --accent-active-bg: #DBEAFE;
    --code-bg: #F1F3F6;
  }}
  [data-theme="dark"] {{
    --bg-canvas: #1C2026;
    --bg-surface: #252B33;
    --bg-elevated: #2D3540;
    --ink-primary: #E2E6EC;
    --ink-secondary: #98A2B3;
    --border: #38414D;
    --accent-error: #DC2626;
    --accent-error-bg: rgba(220, 38, 38, 0.22);
    --accent-warn: #D97706;
    --accent-warn-bg: rgba(217, 119, 6, 0.22);
    --accent-info: #0369A1;
    --accent-info-bg: rgba(3, 105, 161, 0.24);
    --accent-active: #2563EB;
    --accent-active-bg: rgba(37, 99, 235, 0.24);
    --code-bg: #161A20;
  }}
  [data-theme="light"] .svg-dark {{ display: none; }}
  [data-theme="dark"] .svg-light {{ display: none; }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: "Segoe UI", system-ui, -apple-system, Arial, sans-serif;
    background: var(--bg-canvas);
    color: var(--ink-primary);
    line-height: 1.45;
  }}
  header.topbar {{
    position: sticky;
    top: 0;
    z-index: 20;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    padding: 12px 18px;
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    align-items: center;
    justify-content: space-between;
  }}
  .brand {{ display: flex; flex-direction: column; gap: 2px; }}
  .brand h1 {{ margin: 0; font-size: 17px; font-weight: 700; letter-spacing: 0.01em; }}
  .brand .meta {{ font-size: 12px; color: var(--ink-secondary); }}
  .kpis {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }}
  .kpi {{
    font-size: 12px;
    font-weight: 600;
    padding: 4px 10px;
    border: 1px solid var(--border);
    background: var(--bg-elevated);
    border-radius: 4px;
    color: var(--ink-primary);
  }}
  .kpi.sev-error {{ border-color: var(--accent-error); background: var(--accent-error-bg); color: var(--accent-error); }}
  .kpi.sev-warn {{ border-color: var(--accent-warn); background: var(--accent-warn-bg); color: var(--accent-warn); }}
  .kpi.sev-info {{ border-color: var(--accent-info); background: var(--accent-info-bg); color: var(--accent-info); }}
  .controls {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }}
  input.search {{
    padding: 6px 10px;
    font-size: 13px;
    min-width: 210px;
    background: var(--bg-elevated);
    color: var(--ink-primary);
    border: 1px solid var(--border);
    border-radius: 4px;
  }}
  input.search:focus {{ outline: 2px solid var(--accent-active); outline-offset: 1px; }}
  .btn {{
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
    background: var(--bg-elevated);
    color: var(--ink-primary);
    border: 1px solid var(--border);
    border-radius: 4px;
    cursor: pointer;
  }}
  .btn:hover {{ border-color: var(--accent-active); }}
  nav.tabs {{
    display: flex;
    flex-wrap: wrap;
    gap: 2px;
    padding: 0 18px;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
  }}
  .tab-btn {{
    padding: 10px 14px;
    font-size: 13px;
    font-weight: 600;
    color: var(--ink-secondary);
    background: transparent;
    border: none;
    border-bottom: 3px solid transparent;
    cursor: pointer;
  }}
  .tab-btn.active {{
    color: var(--ink-primary);
    border-bottom-color: var(--accent-active);
  }}
  main {{ padding: 16px 18px 40px; max-width: 1440px; margin: 0 auto; }}
  .tab-panel {{ display: none; }}
  .tab-panel.active {{ display: block; }}
  .highlight-banner {{
    display: none;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 8px 12px;
    margin-bottom: 12px;
    border: 1px solid var(--accent-active);
    background: var(--accent-active-bg);
    border-radius: 4px;
    font-size: 13px;
    font-weight: 600;
  }}
  .highlight-banner.visible {{ display: flex; }}
  .card {{
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: 4px;
    margin-bottom: 14px;
    overflow: hidden;
  }}
  .card.pad {{ padding: 14px 16px; }}
  .nw-card.highlighted {{ border: 2px solid var(--accent-active); box-shadow: 0 0 0 2px var(--accent-active-bg); }}
  .nw-head {{
    padding: 10px 14px;
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
  }}
  .nw-title-row {{ display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }}
  .nw-id {{ font-weight: 700; font-family: Consolas, monospace; font-size: 13px; }}
  .nw-nid, .nw-lang {{ font-size: 12px; color: var(--ink-secondary); font-family: Consolas, monospace; }}
  .nw-chips {{ display: flex; gap: 4px; flex-wrap: wrap; align-items: center; }}
  .sym-chip {{
    font-family: Consolas, monospace;
    font-size: 11px;
    padding: 2px 6px;
    background: var(--bg-elevated);
    color: var(--ink-primary);
    border: 1px solid var(--border);
    border-radius: 3px;
    cursor: pointer;
  }}
  .sym-chip.active, .sym-chip:hover {{ border-color: var(--accent-active); background: var(--accent-active-bg); }}
  .nw-svg-wrap {{ padding: 8px; overflow-x: auto; background: var(--bg-elevated); }}
  .svg-slot svg {{ max-width: 100%; height: auto; display: block; }}
  .badge {{
    display: inline-block;
    font-size: 11px;
    font-weight: 700;
    padding: 2px 7px;
    border-radius: 3px;
    border: 1px solid var(--border);
    white-space: nowrap;
  }}
  .badge-neutral {{ background: var(--bg-elevated); color: var(--ink-primary); }}
  .sev-error {{ border-color: var(--accent-error); background: var(--accent-error-bg); color: var(--accent-error); }}
  .sev-warn {{ border-color: var(--accent-warn); background: var(--accent-warn-bg); color: var(--accent-warn); }}
  .sev-info {{ border-color: var(--accent-info); background: var(--accent-info-bg); color: var(--accent-info); }}
  table {{ width: 100%; border-collapse: collapse; background: var(--bg-surface); font-size: 13px; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top; }}
  th {{ background: var(--bg-elevated); color: var(--ink-secondary); font-weight: 700; font-size: 12px; text-transform: uppercase; letter-spacing: 0.03em; }}
  td.num {{ text-align: right; font-family: Consolas, monospace; }}
  .mono {{ font-family: Consolas, "DejaVu Sans Mono", monospace; }}
  .small {{ font-size: 12px; }}
  .muted {{ color: var(--ink-secondary); font-size: 12px; }}
  .empty {{ padding: 18px; color: var(--ink-secondary); text-align: center; }}
  .sym-link, .nw-jump {{
    background: none;
    border: none;
    padding: 0;
    color: var(--accent-active);
    font-family: Consolas, monospace;
    font-size: 12.5px;
    font-weight: 600;
    cursor: pointer;
    text-decoration: underline;
  }}
  .grid-2 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; }}
  .subtabs {{ display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 10px; }}
  .subtab-btn {{
    padding: 6px 10px;
    font-size: 12px;
    font-weight: 600;
    font-family: Consolas, monospace;
    background: var(--bg-surface);
    color: var(--ink-secondary);
    border: 1px solid var(--border);
    border-radius: 4px;
    cursor: pointer;
  }}
  .subtab-btn.active {{ border-color: var(--accent-active); color: var(--ink-primary); background: var(--accent-active-bg); }}
  .subtab-panel {{ display: none; }}
  .subtab-panel.active {{ display: block; }}
  .code-toolbar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 6px 10px;
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-bottom: none;
    border-radius: 4px 4px 0 0;
  }}
  pre.code-box {{
    margin: 0;
    padding: 12px;
    background: var(--code-bg);
    color: var(--ink-primary);
    border: 1px solid var(--border);
    border-radius: 0 0 4px 4px;
    overflow: auto;
    max-height: 620px;
    font-family: Consolas, "DejaVu Sans Mono", monospace;
    font-size: 12px;
    line-height: 1.45;
  }}
  .hidden {{ display: none !important; }}
  .svg-slot text {{ cursor: pointer; }}
</style>
</head>
<body>
<header class="topbar">
  <div class="brand">
    <h1>{_esc(proj_name)}</h1>
    <div class="meta">open-zap ISA-101 Dossier &middot; TIA {_esc(tia_ver)}</div>
  </div>
  <div class="kpis">
    <span class="kpi">{len(networks)} Networks</span>
    <span class="kpi">{len(scl_blocks)} SCL Blocks</span>
    <span class="kpi">{xref.get("total_symbols", 0)} Symbols</span>
    <span class="kpi sev-error">! {err_count} Errors</span>
    <span class="kpi sev-warn">▲ {warn_count} Warnings</span>
    <span class="kpi sev-info">◆ {info_count} Info</span>
  </div>
  <div class="controls">
    <input type="search" id="global-search" class="search" placeholder="Filter networks, tags, rules...">
    <button type="button" id="theme-toggle" class="btn">Toggle Theme</button>
  </div>
</header>

<nav class="tabs" role="tablist">
  <button type="button" class="tab-btn active" data-tab="tab-ladder">Ladder ({len(networks)})</button>
  <button type="button" class="tab-btn" data-tab="tab-scl">SCL Blocks ({len(scl_blocks)})</button>
  <button type="button" class="tab-btn" data-tab="tab-xref">Cross-Reference ({xref.get("total_symbols", 0)})</button>
  <button type="button" class="tab-btn" data-tab="tab-lint">Lint ({len(findings)})</button>
  <button type="button" class="tab-btn" data-tab="tab-hw">Hardware &amp; TOs</button>
  <button type="button" class="tab-btn" data-tab="tab-sysmac">Sysmac Migration</button>
  <button type="button" class="tab-btn" data-tab="tab-plcopen">PLCopen XML</button>
</nav>

<main>
  <div id="highlight-banner" class="highlight-banner">
    <span id="highlight-text"></span>
    <button type="button" id="clear-highlight" class="btn">Clear filter</button>
  </div>

  <section id="tab-ladder" class="tab-panel active">
    {"".join(ladder_cards)}
  </section>

  <section id="tab-scl" class="tab-panel">
    {"".join(scl_panels)}
  </section>

  <section id="tab-xref" class="tab-panel">
    <div class="card">
      <div class="nw-head">
        <span class="small muted">
          Internal: <strong>{xref.get("internal_count", 0)}</strong> &middot;
          Write-only: <strong>{xref.get("write_only_count", 0)}</strong> &middot;
          Read-only: <strong>{xref.get("read_only_count", 0)}</strong>
        </span>
        <select id="xref-class-filter" class="btn" aria-label="Filter classification">
          <option value="all">All classes</option>
          <option value="internal">internal</option>
          <option value="write_only">write_only</option>
          <option value="read_only">read_only</option>
        </select>
      </div>
      <table>
        <thead>
          <tr><th>Symbol</th><th>Class</th><th style="text-align:right">Reads</th><th style="text-align:right">Writes</th><th>Locations</th></tr>
        </thead>
        <tbody>{"".join(xref_rows)}</tbody>
      </table>
    </div>
  </section>

  <section id="tab-lint" class="tab-panel">
    <div class="card">
      <table>
        <thead>
          <tr><th>Severity</th><th>Rule</th><th>Network</th><th>Symbol</th><th>Message</th></tr>
        </thead>
        <tbody>{"".join(lint_rows)}</tbody>
      </table>
    </div>
  </section>

  <section id="tab-hw" class="tab-panel">
    <div class="grid-2">
      <div class="card pad">
        <h3>Hardware MLFBs ({len(hw_list)})</h3>
        <ul>{hw_html}</ul>
      </div>
      <div class="card pad">
        <h3>Technology Objects ({len(to_instances)})</h3>
        <ul>{to_inst_html}</ul>
        <h4>TO Types</h4>
        <ul>{to_type_html}</ul>
      </div>
      <div class="card pad">
        <h3>HMI Inventory ({len(hmi_screens)} screens, {len(hmi_widgets)} widgets)</h3>
        <ul>{hmi_html}</ul>
      </div>
    </div>
  </section>

  <section id="tab-sysmac" class="tab-panel">
    <div class="subtabs">{"".join(sysmac_btns)}</div>
    {"".join(sysmac_panels)}
  </section>

  <section id="tab-plcopen" class="tab-panel">
    <div class="code-toolbar">
      <span class="mono small">plcopen.xml</span>
      <button type="button" class="btn copy-btn" data-copy-target="plcopen-code">Copy</button>
    </div>
    <pre class="code-box" id="plcopen-code">{_esc(plcopen_xml)}</pre>
  </section>
</main>

<script>
(function() {{
  const KNOWN_SYMBOLS = new Set({known_symbols_json});
  let activeSymbol = null;

  function switchTab(tabId) {{
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === tabId));
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === tabId));
  }}

  document.querySelectorAll('.tab-btn').forEach(btn => {{
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  }});

  document.querySelectorAll('.subtab-btn').forEach(btn => {{
    btn.addEventListener('click', () => {{
      const target = btn.dataset.subtab;
      document.querySelectorAll('.subtab-btn').forEach(b => b.classList.toggle('active', b === btn));
      document.querySelectorAll('.subtab-panel').forEach(p => p.classList.toggle('active', p.id === target));
    }});
  }});

  document.getElementById('theme-toggle').addEventListener('click', () => {{
    const root = document.documentElement;
    root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
  }});

  function applyFilters() {{
    const q = (document.getElementById('global-search').value || '').trim().toLowerCase();
    const clsFilter = (document.getElementById('xref-class-filter').value || 'all');

    document.querySelectorAll('.nw-card').forEach(card => {{
      const hay = card.dataset.search || '';
      let show = !q || hay.includes(q);
      if (activeSymbol) {{
        let syms = [];
        try {{ syms = JSON.parse(card.dataset.symbols || '[]'); }} catch (e) {{}}
        const hit = syms.includes(activeSymbol);
        card.classList.toggle('highlighted', hit);
        show = show && hit;
      }} else {{
        card.classList.remove('highlighted');
      }}
      card.classList.toggle('hidden', !show);
    }});

    document.querySelectorAll('.sym-chip').forEach(chip => {{
      chip.classList.toggle('active', !!activeSymbol && chip.dataset.sym === activeSymbol);
    }});

    document.querySelectorAll('.xref-row').forEach(row => {{
      const hay = row.dataset.search || '';
      const clsOk = clsFilter === 'all' || row.dataset.class === clsFilter;
      row.classList.toggle('hidden', !(clsOk && (!q || hay.includes(q))));
    }});

    document.querySelectorAll('.lint-row').forEach(row => {{
      const hay = row.dataset.search || '';
      row.classList.toggle('hidden', !!q && !hay.includes(q));
    }});
  }}

  function highlightSymbol(sym) {{
    if (!sym) return;
    activeSymbol = sym;
    const banner = document.getElementById('highlight-banner');
    const matches = Array.from(document.querySelectorAll('.nw-card')).filter(card => {{
      try {{ return JSON.parse(card.dataset.symbols || '[]').includes(sym); }} catch (e) {{ return false; }}
    }}).length;
    document.getElementById('highlight-text').textContent = 'Highlighting tag "' + sym + '" (' + matches + ' network(s))';
    banner.classList.add('visible');
    switchTab('tab-ladder');
    applyFilters();
  }}

  function clearHighlight() {{
    activeSymbol = null;
    document.getElementById('highlight-banner').classList.remove('visible');
    applyFilters();
  }}

  document.getElementById('clear-highlight').addEventListener('click', clearHighlight);
  document.getElementById('global-search').addEventListener('input', applyFilters);
  document.getElementById('xref-class-filter').addEventListener('change', applyFilters);

  document.querySelectorAll('.sym-link, .sym-chip').forEach(el => {{
    el.addEventListener('click', () => highlightSymbol(el.dataset.sym));
  }});

  document.querySelectorAll('.nw-jump').forEach(el => {{
    el.addEventListener('click', () => {{
      clearHighlight();
      switchTab('tab-ladder');
      const card = document.getElementById('nw-' + el.dataset.nw);
      if (card) card.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
    }});
  }});

  document.querySelectorAll('.scl-jump').forEach(el => {{
    el.addEventListener('click', () => {{
      clearHighlight();
      switchTab('tab-scl');
      const card = document.getElementById('scl-block-' + el.dataset.sclBlock);
      if (card) card.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
    }});
  }});

  document.querySelectorAll('.svg-slot svg text').forEach(t => {{
    t.addEventListener('click', () => {{
      const txt = (t.textContent || '').trim();
      if (KNOWN_SYMBOLS.has(txt)) highlightSymbol(txt);
    }});
  }});

  document.querySelectorAll('.copy-btn').forEach(btn => {{
    btn.addEventListener('click', async () => {{
      const target = document.getElementById(btn.dataset.copyTarget);
      if (!target) return;
      try {{
        await navigator.clipboard.writeText(target.textContent);
        const orig = btn.textContent;
        btn.textContent = 'Copied';
        setTimeout(() => btn.textContent = orig, 1200);
      }} catch (e) {{
        const range = document.createRange();
        range.selectNodeContents(target);
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
      }}
    }});
  }});
}})();
</script>
</body>
</html>
"""


def write_html_dossier(project: dict[str, Any], out_path: Path, *, theme: str = "light") -> Path:
    """Write the self-contained ISA-101 interactive HTML dossier to `out_path`."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_html_dossier(project, theme=theme), encoding="utf-8")
    return out_path
