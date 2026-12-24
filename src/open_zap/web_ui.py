"""
web_ui.py — Zero-dependency localhost browser GUI (`open-zap ui`) built on
Python stdlib `http.server.ThreadingHTTPServer`.
"""

from __future__ import annotations

import html
import io
import json
import re
import tempfile
import threading
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .diff import diff_projects, format_diff_markdown
from .extractor import process_project
from .html_dossier import render_html_dossier
from .linter import lint_project
from .plcopen import export_plcopen_xml
from .svg_renderer import render_project_svg
from .sysmac_migration import generate_sysmac_migration
from .xref import build_xref


def _safe_upload_name(name: str, fallback: str = "upload.zap18") -> str:
    base = Path(name or fallback).name
    cleaned = re.sub(r'[^A-Za-z0-9._-]+', "_", base).strip("._")
    return cleaned or fallback


def _parse_multipart(content_type: str, body: bytes) -> list[tuple[str, str, bytes]]:
    """Minimal pure-stdlib multipart/form-data parser returning (field, filename, data)."""
    m = re.search(r'boundary=(?:"([^"]+)"|([^\s;]+))', content_type, re.I)
    if not m:
        return []
    boundary = (m.group(1) or m.group(2)).encode("latin-1")
    delim = b"--" + boundary
    parts: list[tuple[str, str, bytes]] = []
    for chunk in body.split(delim)[1:]:
        if chunk.startswith(b"--"):
            break
        if chunk.startswith(b"\r\n"):
            chunk = chunk[2:]
        sep = chunk.find(b"\r\n\r\n")
        if sep == -1:
            continue
        raw_hdr = chunk[:sep].decode("latin-1", errors="replace")
        payload = chunk[sep + 4 :]
        if payload.endswith(b"\r\n"):
            payload = payload[:-2]
        fn_match = re.search(r'filename="([^"]*)"', raw_hdr, re.I)
        nm_match = re.search(r'name="([^"]*)"', raw_hdr, re.I)
        if fn_match or nm_match:
            parts.append(
                (
                    nm_match.group(1) if nm_match else "file",
                    fn_match.group(1) if fn_match else "",
                    payload,
                )
            )
    return parts


def _load_archive_bytes(filename: str, data: bytes) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="open_zap_ui_") as td:
        target = Path(td) / _safe_upload_name(filename)
        target.write_bytes(data)
        items = process_project(target, None)
        if not items:
            raise ValueError(f"No TIA Portal project found in {filename}")
        return items[0]


def _project_summary(project: dict[str, Any]) -> dict[str, Any]:
    findings = lint_project(project)
    xref = build_xref(project)
    return {
        "project_name": project.get("project_name") or "project",
        "tia_version": (project.get("metadata") or {}).get("tia_version") or "Unknown",
        "networks_count": len(project.get("networks") or []),
        "symbols_count": xref.get("total_symbols", 0),
        "lint_counts": {
            "error": sum(1 for f in findings if f.get("severity") == "ERROR"),
            "warning": sum(1 for f in findings if f.get("severity") == "WARNING"),
            "info": sum(1 for f in findings if f.get("severity") == "INFO"),
        },
    }


def _build_shell_html(initial_summary: dict[str, Any] | None) -> str:
    has_proj = initial_summary is not None
    proj_label = html.escape(initial_summary["project_name"]) if initial_summary else "No project loaded"
    iframe_src = "/api/dossier" if has_proj else "about:blank"
    dl_disabled = "" if has_proj else " disabled"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>open-zap — Local Browser UI</title>
<style>
  :root {{
    --bg-canvas: #ECEEF2;
    --bg-surface: #F7F8FA;
    --ink-primary: #1E242B;
    --ink-secondary: #525D6B;
    --border: #CFD5DE;
    --accent-active: #2563EB;
    --accent-error: #DC2626;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: "Segoe UI", system-ui, -apple-system, Arial, sans-serif;
    background: var(--bg-canvas);
    color: var(--ink-primary);
    display: flex;
    flex-direction: column;
    height: 100vh;
  }}
  header {{
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    padding: 10px 16px;
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: center;
    justify-content: space-between;
  }}
  .title {{ font-weight: 700; font-size: 15px; }}
  .sub {{ font-size: 12px; color: var(--ink-secondary); }}
  .toolbar {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }}
  .btn, a.btn {{
    padding: 6px 11px;
    font-size: 12px;
    font-weight: 600;
    background: #FFFFFF;
    color: var(--ink-primary);
    border: 1px solid var(--border);
    border-radius: 4px;
    cursor: pointer;
    text-decoration: none;
  }}
  .btn:hover:not(:disabled), a.btn:hover {{ border-color: var(--accent-active); }}
  .btn:disabled {{ opacity: 0.45; cursor: not-allowed; }}
  .drop-bar {{
    padding: 10px 16px;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    align-items: center;
    justify-content: space-between;
  }}
  .drop-zone {{
    flex: 1;
    min-width: 240px;
    padding: 10px 14px;
    border: 2px dashed var(--border);
    border-radius: 4px;
    font-size: 13px;
    color: var(--ink-secondary);
    text-align: center;
    background: #FFFFFF;
  }}
  .drop-zone.dragover {{ border-color: var(--accent-active); color: var(--ink-primary); }}
  #status {{ font-size: 12px; color: var(--ink-secondary); }}
  #status.err {{ color: var(--accent-error); font-weight: 600; }}
  iframe#dossier-frame {{
    flex: 1;
    width: 100%;
    border: none;
    background: var(--bg-canvas);
  }}
</style>
</head>
<body>
<header>
  <div>
    <div class="title" data-i18n="title">open-zap Local UI</div>
    <div class="sub" id="project-label"{"" if has_proj else ' data-i18n="no_project"'}>{proj_label}</div>
  </div>
  <div class="toolbar">
    <button type="button" class="btn" id="btn-lang">EN / ES</button>
    <button type="button" class="btn" id="btn-theme" data-i18n="toggle_theme">Toggle Theme</button>
    <a class="btn" id="dl-html" href="/api/download/dossier.html"{dl_disabled} data-i18n="dl_html">Download HTML</a>
    <a class="btn" id="dl-plcopen" href="/api/download/plcopen.xml"{dl_disabled}>PLCopen XML</a>
    <a class="btn" id="dl-svg" href="/api/download/ladder_all.svg"{dl_disabled} data-i18n="dl_svg">Ladder SVG</a>
    <a class="btn" id="dl-sysmac" href="/api/download/sysmac_migration.zip"{dl_disabled} data-i18n="dl_sysmac">Sysmac ZIP</a>
  </div>
</header>
<div class="drop-bar">
  <div class="drop-zone" id="drop-zone">
    <span data-i18n="drop_prompt">Drop a .zap*, .zip, or SimaticML .xml file here, or choose a file:</span>
    <input type="file" id="file-input" accept=".zap15,.zap16,.zap17,.zap18,.zap19,.zap20,.zap21,.zip,.xml">
  </div>
  <span id="status">{'Loaded pre-selected archive.' if has_proj else 'Waiting for archive...'}</span>
</div>
<iframe id="dossier-frame" src="{iframe_src}" title="open-zap Dossier"></iframe>
<script>
(function() {{
  const dz = document.getElementById('drop-zone');
  const fi = document.getElementById('file-input');
  const st = document.getElementById('status');
  const frame = document.getElementById('dossier-frame');
  const label = document.getElementById('project-label');
  const hasInitial = {'true' if has_proj else 'false'};

  const I18N = {{
    en: {{
      title: 'open-zap Local UI',
      no_project: 'No project loaded',
      dl_html: 'Download HTML',
      dl_svg: 'Ladder SVG',
      dl_sysmac: 'Sysmac ZIP',
      drop_prompt: 'Drop a .zap*, .zip, or SimaticML .xml file here, or choose a file:',
      waiting: 'Waiting for archive...',
      preloaded: 'Loaded pre-selected archive.',
      inspecting: 'Inspecting ',
      loaded: 'Loaded ',
      networks: 'networks',
      symbols: 'symbols',
      toggle_theme: 'Toggle Theme'
    }},
    es: {{
      title: 'Interfaz Local open-zap',
      no_project: 'Ningún proyecto cargado',
      dl_html: 'Descargar HTML',
      dl_svg: 'SVG Escalera',
      dl_sysmac: 'ZIP Sysmac',
      drop_prompt: 'Arrastra un archivo .zap*, .zip o SimaticML .xml aquí, o selecciona un archivo:',
      waiting: 'Esperando archivo...',
      preloaded: 'Archivo preseleccionado cargado.',
      inspecting: 'Inspeccionando ',
      loaded: 'Cargado ',
      networks: 'redes',
      symbols: 'etiquetas',
      toggle_theme: 'Cambiar Tema'
    }}
  }};

  let currentLang = (() => {{ try {{ return localStorage.getItem('open_zap_lang'); }} catch (e) {{ return null; }} }})() || 'en';
  if (currentLang !== 'es') currentLang = 'en';

  function syncIframeState() {{
    const theme = document.documentElement.dataset.theme || 'light';
    try {{
      if (frame.contentWindow) {{
        frame.contentWindow.postMessage({{ type: 'open-zap-lang', lang: currentLang }}, '*');
        frame.contentWindow.postMessage({{ type: 'open-zap-theme', theme }}, '*');
      }}
    }} catch (e) {{}}
  }}

  function applyLang(lang, persist) {{
    currentLang = (lang === 'es') ? 'es' : 'en';
    document.documentElement.lang = currentLang;
    const dict = I18N[currentLang];
    document.querySelectorAll('[data-i18n]').forEach(el => {{
      const k = el.dataset.i18n;
      if (dict[k] !== undefined) el.textContent = dict[k];
    }});
    if (!st.dataset.custom) {{
      st.textContent = hasInitial ? dict.preloaded : dict.waiting;
    }}
    const bl = document.getElementById('btn-lang');
    if (bl) bl.textContent = currentLang === 'es' ? 'ES / EN' : 'EN / ES';
    if (persist) {{
      try {{ localStorage.setItem('open_zap_lang', currentLang); }} catch (e) {{}}
    }}
    syncIframeState();
  }}

  document.getElementById('btn-lang').addEventListener('click', () => {{
    applyLang(currentLang === 'en' ? 'es' : 'en', true);
  }});
  document.getElementById('btn-theme').addEventListener('click', () => {{
    const root = document.documentElement;
    root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
    syncIframeState();
  }});
  window.addEventListener('message', (ev) => {{
    if (ev && ev.data && ev.data.type === 'open-zap-ready') {{
      syncIframeState();
    }}
  }});
  frame.addEventListener('load', syncIframeState);
  applyLang(currentLang, false);

  async function uploadFile(file) {{
    if (!file) return;
    const dict = I18N[currentLang];
    st.className = '';
    st.dataset.custom = '1';
    st.textContent = dict.inspecting + file.name + '...';
    try {{
      const buf = await file.arrayBuffer();
      const resp = await fetch('/api/inspect', {{
        method: 'POST',
        headers: {{ 'X-Filename': file.name, 'Content-Type': 'application/octet-stream' }},
        body: buf
      }});
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || ('HTTP ' + resp.status));
      label.removeAttribute('data-i18n');
      label.textContent = data.project_name + ' (TIA ' + data.tia_version + ') — ' + data.networks_count + ' ' + dict.networks + ', ' + data.symbols_count + ' ' + dict.symbols;
      frame.src = '/api/dossier?t=' + Date.now();
      st.textContent = dict.loaded + file.name;
    }} catch (err) {{
      st.className = 'err';
      st.textContent = 'Error: ' + err.message;
    }}
  }}

  fi.addEventListener('change', () => uploadFile(fi.files[0]));
  ['dragenter', 'dragover'].forEach(ev => dz.addEventListener(ev, e => {{ e.preventDefault(); dz.classList.add('dragover'); }}));
  ['dragleave', 'drop'].forEach(ev => dz.addEventListener(ev, e => {{ e.preventDefault(); dz.classList.remove('dragover'); }}));
  dz.addEventListener('drop', e => {{
    if (e.dataTransfer.files && e.dataTransfer.files.length) uploadFile(e.dataTransfer.files[0]);
  }});
}})();
</script>
</body>
</html>
"""


class _UIState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.project: dict[str, Any] | None = None
        self.dossier_html: str | None = None

    def set_project(self, project: dict[str, Any]) -> dict[str, Any]:
        dossier = render_html_dossier(project)
        with self.lock:
            self.project = project
            self.dossier_html = dossier
        return _project_summary(project)

    def get(self) -> tuple[dict[str, Any] | None, str | None]:
        with self.lock:
            return self.project, self.dossier_html


def create_ui_server(
    initial_archive: Path | None = None,
    *,
    host: str = "127.0.0.1",
    port: int = 0,
) -> ThreadingHTTPServer:
    """Create a localhost-bound ThreadingHTTPServer for the open-zap browser UI."""
    state = _UIState()
    if initial_archive is not None:
        items = process_project(Path(initial_archive), None)
        if items:
            state.set_project(items[0])

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_bytes(self, status: int, content_type: str, data: bytes, filename: str | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, status: int, payload: Any) -> None:
            raw = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
            self._send_bytes(status, "application/json; charset=utf-8", raw)

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            proj, dossier = state.get()

            if path == "/":
                summary = _project_summary(proj) if proj is not None else None
                page = _build_shell_html(summary).encode("utf-8")
                self._send_bytes(200, "text/html; charset=utf-8", page)
                return

            if path == "/api/dossier":
                if dossier is None:
                    self._send_json(404, {"error": "No project loaded"})
                    return
                self._send_bytes(200, "text/html; charset=utf-8", dossier.encode("utf-8"))
                return

            if path.startswith("/api/download/"):
                kind = path.removeprefix("/api/download/")
                if proj is None or dossier is None:
                    self._send_json(404, {"error": "No project loaded"})
                    return
                if kind == "dossier.html":
                    self._send_bytes(200, "text/html; charset=utf-8", dossier.encode("utf-8"), "dossier.html")
                    return
                if kind == "plcopen.xml":
                    xml = export_plcopen_xml(proj).encode("utf-8")
                    self._send_bytes(200, "application/xml; charset=utf-8", xml, "plcopen.xml")
                    return
                if kind == "ladder_all.svg":
                    svg = render_project_svg(proj, theme="light").encode("utf-8")
                    self._send_bytes(200, "image/svg+xml; charset=utf-8", svg, "ladder_all.svg")
                    return
                if kind == "sysmac_migration.zip":
                    artifacts = generate_sysmac_migration(proj)
                    buf = io.BytesIO()
                    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                        for fname, content in artifacts.items():
                            zf.writestr(fname, content)
                    self._send_bytes(200, "application/zip", buf.getvalue(), "sysmac_migration.zip")
                    return
                self._send_json(404, {"error": f"Unknown download kind: {kind}"})
                return

            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            length = int(self.headers.get("Content-Length") or "0")
            body = self.rfile.read(length) if length > 0 else b""
            ctype = self.headers.get("Content-Type") or ""

            if path == "/api/inspect":
                try:
                    if "multipart/form-data" in ctype.lower():
                        parts = _parse_multipart(ctype, body)
                        if not parts:
                            raise ValueError("No file found in multipart upload")
                        _, fname, data = parts[0]
                    else:
                        fname = self.headers.get("X-Filename") or "upload.zap18"
                        data = body
                    if not data:
                        raise ValueError("Empty upload body")
                    project = _load_archive_bytes(fname, data)
                    summary = state.set_project(project)
                    _, dossier = state.get()
                    summary["dossier_html"] = dossier
                    self._send_json(200, summary)
                except Exception as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            if path == "/api/diff":
                try:
                    if "multipart/form-data" not in ctype.lower():
                        raise ValueError("Expected multipart/form-data with two archives")
                    parts = [p for p in _parse_multipart(ctype, body) if p[2]]
                    if len(parts) < 2:
                        raise ValueError("Two archive files are required for diff")
                    old_proj = _load_archive_bytes(parts[0][1] or "old.zap18", parts[0][2])
                    new_proj = _load_archive_bytes(parts[1][1] or "new.zap18", parts[1][2])
                    diff = diff_projects(old_proj, new_proj)
                    self._send_json(200, {"diff": diff, "markdown": format_diff_markdown(diff)})
                except Exception as exc:
                    self._send_json(400, {"error": str(exc)})
                return

            self._send_json(404, {"error": "Not found"})

    server = ThreadingHTTPServer((host, port), Handler)
    return server


def serve_ui(
    initial_archive: Path | None = None,
    *,
    port: int = 8765,
    open_browser: bool = True,
) -> None:
    """Start the localhost open-zap browser UI and block until Ctrl+C."""
    server = create_ui_server(initial_archive, host="127.0.0.1", port=port)
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"
    print(f"open-zap UI running at {url} (Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
