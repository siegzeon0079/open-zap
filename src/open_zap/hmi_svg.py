"""Clean-room, zero-dependency ISA-101 SVG wireframe renderer for HMI widgets."""

from __future__ import annotations

import html
from typing import Any


def _esc(val: Any) -> str:
    return html.escape(str(val if val is not None else ""), quote=True)


def _truncate_label(text: str, width: float) -> str:
    max_chars = max(3, int((width - 10) / 6.5))
    if len(text) <= max_chars:
        return text
    if max_chars <= 4:
        return text[:max_chars]
    return text[: max_chars - 1] + "…"


def render_hmi_wireframe_svg(hmi_inventory: dict[str, Any]) -> str | None:
    """Render an ISA-101 SVG screen wireframe from positioned HMI widget_details.

    Returns ``None`` when no widgets carry numeric ``left``, ``top``, ``width``,
    and ``height`` bounds.
    """
    raw_details = list((hmi_inventory or {}).get("widget_details") or [])
    positioned: list[dict[str, Any]] = []
    for wd in raw_details:
        if not isinstance(wd, dict):
            continue
        left = wd.get("left")
        top = wd.get("top")
        width = wd.get("width")
        height = wd.get("height")
        if (
            isinstance(left, (int, float))
            and not isinstance(left, bool)
            and isinstance(top, (int, float))
            and not isinstance(top, bool)
            and isinstance(width, (int, float))
            and not isinstance(width, bool)
            and isinstance(height, (int, float))
            and not isinstance(height, bool)
            and width > 0
            and height > 0
        ):
            positioned.append(
                {
                    "name": str(wd.get("name") or "Widget"),
                    "class": str(wd.get("class") or "Widget"),
                    "left": float(left),
                    "top": float(top),
                    "width": float(width),
                    "height": float(height),
                }
            )

    if not positioned:
        return None

    header_h = 34.0
    pad = 24.0
    max_right = max(w["left"] + w["width"] for w in positioned)
    max_bottom = max(w["top"] + w["height"] for w in positioned)
    canvas_w = int(round(min(max(max_right + pad * 2, 400.0), 4096.0)))
    canvas_h = int(round(min(max(max_bottom + header_h + pad * 2, 240.0), 4096.0)))

    screens = [str(s) for s in ((hmi_inventory or {}).get("screens") or []) if s]
    screen_label = ", ".join(screens[:4]) if screens else "HMI Screen"
    if len(screens) > 4:
        screen_label += f" (+{len(screens) - 4})"
    header_text = f"{screen_label} — {len(positioned)} positioned widget(s)"

    lines: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{canvas_w}" height="{canvas_h}" '
        f'viewBox="0 0 {canvas_w} {canvas_h}" style="max-width:100%;height:auto" '
        f'role="img" aria-label="{_esc(header_text)}">',
        "<style>",
        "  .oz-hmi-bg { fill: var(--bg-canvas, #f1f5f9); }",
        "  .oz-hmi-hdr { fill: var(--bg-surface, #e2e8f0); stroke: var(--border, #cbd5e1); stroke-width: 1; }",
        "  .oz-hmi-title { font-family: 'Segoe UI', Arial, sans-serif; font-size: 12px; font-weight: 600; fill: var(--ink-primary, #0f172a); }",
        "  .oz-hmi-frame { fill: var(--bg-surface, #ffffff); stroke: var(--border, #94a3b8); stroke-width: 1; }",
        "  .oz-hmi-btn { fill: var(--bg-elevated, #e2e8f0); stroke: var(--accent-active, #2563eb); stroke-width: 1.5; }",
        "  .oz-hmi-circle { fill: var(--bg-elevated, #e2e8f0); stroke: var(--accent-active, #2563eb); stroke-width: 1.5; }",
        "  .oz-hmi-text { fill: var(--bg-canvas, #f8fafc); stroke: var(--border, #94a3b8); stroke-width: 1; stroke-dasharray: 4 3; }",
        "  .oz-hmi-io { fill: var(--bg-canvas, #f8fafc); stroke: var(--ink-secondary, #475569); stroke-width: 1.2; }",
        "  .oz-hmi-other { fill: var(--bg-elevated, #f1f5f9); stroke: var(--border, #64748b); stroke-width: 1; }",
        "  .oz-hmi-lbl { font-family: 'Segoe UI', Arial, sans-serif; font-size: 11px; fill: var(--ink-primary, #0f172a); }",
        "  .oz-hmi-cls { font-family: ui-monospace, Consolas, monospace; font-size: 9px; fill: var(--ink-secondary, #475569); }",
        "</style>",
        f'<rect class="oz-hmi-bg" x="0" y="0" width="{canvas_w}" height="{canvas_h}" rx="4"/>',
        f'<rect class="oz-hmi-hdr" x="0" y="0" width="{canvas_w}" height="{int(header_h)}" rx="4"/>',
        f'<text class="oz-hmi-title" x="12" y="21">{_esc(header_text)}</text>',
        f'<rect class="oz-hmi-frame" x="{pad:.1f}" y="{header_h + pad:.1f}" '
        f'width="{max(canvas_w - pad * 2, 100.0):.1f}" height="{max(canvas_h - header_h - pad * 2, 80.0):.1f}" rx="2"/>',
    ]

    for w in positioned:
        name = w["name"]
        cls = w["class"]
        x = w["left"] + pad
        y = w["top"] + header_h + pad
        bw = w["width"]
        bh = w["height"]
        cx = x + bw / 2.0
        cy = y + bh / 2.0
        tip = f"{name} ({cls}) — {int(round(w['left']))},{int(round(w['top']))} {int(round(bw))}×{int(round(bh))}"
        short_name = _truncate_label(name, bw)

        lines.append("<g>")
        lines.append(f"  <title>{_esc(tip)}</title>")
        if cls == "Button":
            lines.append(
                f'  <rect class="oz-hmi-btn" x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="6"/>'
            )
            lines.append(
                f'  <text class="oz-hmi-lbl" x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle">{_esc(short_name)}</text>'
            )
        elif cls in ("Circle", "Ellipse"):
            rx = bw / 2.0
            ry = bh / 2.0
            lines.append(
                f'  <ellipse class="oz-hmi-circle" cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}"/>'
            )
            lines.append(
                f'  <text class="oz-hmi-lbl" x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle">{_esc(short_name)}</text>'
            )
        elif cls in ("TextField", "IOField", "SymbolicIOField"):
            rect_cls = "oz-hmi-io" if cls in ("IOField", "SymbolicIOField") else "oz-hmi-text"
            lines.append(
                f'  <rect class="{rect_cls}" x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3"/>'
            )
            if cls in ("IOField", "SymbolicIOField") and bw >= 34 and bh >= 20:
                badge = "IO" if cls == "IOField" else "SYM"
                lines.append(
                    f'  <text class="oz-hmi-cls" x="{x + 5:.1f}" y="{y + 11:.1f}">{badge}</text>'
                )
            lines.append(
                f'  <text class="oz-hmi-lbl" x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle">{_esc(short_name)}</text>'
            )
        else:
            lines.append(
                f'  <rect class="oz-hmi-other" x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3"/>'
            )
            if bh >= 30 and bw >= 48:
                lines.append(
                    f'  <text class="oz-hmi-cls" x="{cx:.1f}" y="{cy - 4:.1f}" text-anchor="middle">{_esc(_truncate_label(cls, bw))}</text>'
                )
                lines.append(
                    f'  <text class="oz-hmi-lbl" x="{cx:.1f}" y="{cy + 10:.1f}" text-anchor="middle">{_esc(short_name)}</text>'
                )
            else:
                lines.append(
                    f'  <text class="oz-hmi-lbl" x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle">{_esc(short_name)}</text>'
                )
        lines.append("</g>")

    lines.append("</svg>")
    return "\n".join(lines)
