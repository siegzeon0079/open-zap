"""open-zap: offline Siemens TIA Portal project extractor, PLCopen exporter, SVG renderer, diff, and linter."""

__version__ = "0.11.1"

from .diff import diff_projects, format_diff_markdown
from .extractor import (
    parse_flgnets,
    parse_ident_xml_parts,
    process_loaded_project,
    process_project,
)
from .hmi_svg import render_hmi_screen_wireframes, render_hmi_wireframe_svg
from .html_dossier import render_html_dossier, write_html_dossier
from .linter import (
    LINT_RULES,
    format_lint_report,
    format_lint_sarif,
    lint_project,
    write_lint_sarif,
)
from .plcopen import export_plcopen_xml, write_plcopen_xml
from .scl import decode_scl_source, parse_scl_sources
from .simaticml import is_simaticml_xml, load_simaticml_project
from .svg_renderer import render_network_svg, render_project_svg, write_project_svgs
from .sysmac_migration import (
    generate_sysmac_migration,
    render_network_st,
    write_sysmac_migration,
)
from .xref import build_xref, format_xref_markdown

__all__ = [
    "LINT_RULES",
    "__version__",
    "build_xref",
    "decode_scl_source",
    "diff_projects",
    "export_plcopen_xml",
    "format_diff_markdown",
    "format_lint_report",
    "format_lint_sarif",
    "format_xref_markdown",
    "generate_sysmac_migration",
    "is_simaticml_xml",
    "lint_project",
    "load_simaticml_project",
    "parse_flgnets",
    "parse_ident_xml_parts",
    "parse_scl_sources",
    "process_loaded_project",
    "process_project",
    "render_hmi_screen_wireframes",
    "render_hmi_wireframe_svg",
    "render_html_dossier",
    "render_network_st",
    "render_network_svg",
    "render_project_svg",
    "write_html_dossier",
    "write_lint_sarif",
    "write_plcopen_xml",
    "write_project_svgs",
    "write_sysmac_migration",
]
