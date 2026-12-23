"""open-zap: offline Siemens TIA Portal project extractor, PLCopen exporter, SVG renderer, diff, and linter."""

from .diff import diff_projects, format_diff_markdown
from .extractor import (
    parse_flgnets,
    parse_ident_xml_parts,
    process_loaded_project,
    process_project,
)
from .linter import format_lint_report, lint_project
from .plcopen import export_plcopen_xml, write_plcopen_xml
from .svg_renderer import render_network_svg, render_project_svg, write_project_svgs

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "diff_projects",
    "export_plcopen_xml",
    "format_diff_markdown",
    "format_lint_report",
    "lint_project",
    "parse_flgnets",
    "parse_ident_xml_parts",
    "process_loaded_project",
    "process_project",
    "render_network_svg",
    "render_project_svg",
    "write_plcopen_xml",
    "write_project_svgs",
]
