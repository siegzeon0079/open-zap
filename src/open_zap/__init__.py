"""open-zap: offline Siemens TIA Portal project extractor and PLCopen TC6 XML 2.01 exporter."""

from .extractor import (
    parse_flgnets,
    parse_ident_xml_parts,
    process_loaded_project,
    process_project,
)
from .plcopen import export_plcopen_xml, write_plcopen_xml
from .svg_renderer import render_network_svg, render_project_svg, write_project_svgs

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "export_plcopen_xml",
    "parse_flgnets",
    "parse_ident_xml_parts",
    "process_loaded_project",
    "process_project",
    "render_network_svg",
    "render_project_svg",
    "write_plcopen_xml",
    "write_project_svgs",
]
