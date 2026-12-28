# TIA Portal Programming & Analysis Guide (`open-zap`)

> **Clean-room notice:** All rendering paths, `PLCopen` export behavior, `xref` classifications, lint rules (`OZ001`–`OZ008`), and cross-vendor migration helpers below are verified strictly against `src/open_zap/`.

---

## 1. Visualizers & Exporters

| Feature | Module | Behavior |
| :--- | :--- | :--- |
| **LAD SVG Renderer** | `src/open_zap/svg_renderer.py` | Zero-dependency standalone SVG Ladder Diagram renderer driven by extracted `<FlgNet>` elements and `<Wire>` `pcon_links`. |
| **GRAPH (SFC) Parser & SVG** | `src/open_zap/graph.py` | Clean-room TIA Portal GRAPH (SFC) parser with ISA-101 SVG and Markdown renderers. |
| **HMI Wireframe SVG** | `src/open_zap/hmi_svg.py` | Clean-room ISA-101 SVG wireframe renderer for extracted HMI widgets. |
| **HTML Dossier** | `src/open_zap/html_dossier.py` | Single-file, zero-dependency ISA-101 interactive HTML dossier. |
| **PLCopen TC6 XML 2.01** | `src/open_zap/plcopen.py` | Exports extracted projects to PLCopen TC6 XML `2.01` (`IEC 61131-10`). |
| **Semantic Diff** | `src/open_zap/diff.py` | Zero-dependency semantic diff between two extracted `open-zap` projects. |
| **Sysmac Migration** | `src/open_zap/sysmac_migration.py` | Clean-room translation layer targeting Omron Sysmac Studio (NJ/NX): sanitizes identifiers, translates LAD networks (`_translate_network()`), maps Siemens types (`_infer_var_type()`), and handles FB instance outputs (`_match_fb_output_access()`). |

---

## 2. Tag Cross-Reference (`src/open_zap/xref.py`)

`build_xref(project)` scans both **LAD networks** (`project["networks"]`) and **SCL blocks** (`project["scl_blocks"]`), returning `reads`, `writes`, `call_sites`, and classification:

- **`internal`**: tag has both reads and writes
- **`write_only`**: outputs or dead coils (written, never read)
- **`read_only`**: inputs, HMI references, or read-only DB values (read, never written)

### LAD Access Rules (`_classify_access`)
- **Coils** (`coil`, `ncoil`, `pcoil`, `scoil`, `rcoil`, `setcoil`, `resetcoil`) → `write`
- **Contacts** (`contact`, `pcontact`, `ncontact`) → `read`
- **`move` / `sel` / `Call` blocks** → `write` for output pins (`done`, `busy`, `active`, `error`, `errorid`, `status`, `commandaborted`, `invelocity`, `inposition`, `q`, `et`, `out`, `ret_val`, `eno`, or any pin starting with `out`); `read` otherwise.
- **Call sites:** `Call` elements with resolved `instance` names (excluding `Ref#` / `Inst#`) are recorded in `call_sites` and attached as read+write on the instance symbol.
- **Ignored values:** literals (`_BOOL_LITERALS`, numeric, typed literals like `TIME#...`, base literals `2#`/`8#`/`16#`), quoted strings, empty strings, and `Ref#`/`Inst#` placeholders.

### SCL Analysis (`mask_scl_comments_and_strings`, `_tokenize_scl`, `_scan_scl_block`)
- Masks `//...`, `(*...*)`, `/*...*/`, and single-quoted `'...'` strings (handling `$'` and `''` escapes) while preserving exact 1-based line numbers.
- Skips `VAR`…`END_VAR` declaration blocks (`_SCL_VAR_OPENERS`).
- Classifies assignment LHS (`:=`), `FOR` loop variables, and formal output bindings (`OutParam => target`) as `write`; expressions and formal input bindings (`InParam := expr`) as `read`.

---

## 3. Static PLC Linter (`OZ001`–`OZ008`, `src/open_zap/linter.py`)

`lint_project(project)` executes **OZ001–OZ008** across LAD networks and SCL blocks, supporting human-readable text (`format_lint_report()`) and **SARIF 2.1.0** (`format_lint_sarif()` / `write_lint_sarif()`, with portable sanitized URIs via `_sanitize_source_uri()` and SHA-256 `openZapFindingId/v1` partial fingerprints):

| Rule | Level | Description |
| :--- | :--- | :--- |
| `OZ001` | `ERROR` (`error`) | **DuplicateCoilWrite:** Duplicate standard coil (`coil`, `ncoil`, `pcoil`) writing to the same tag. |
| `OZ002` | `WARNING` (`warning`) | **SetResetImbalance:** `SCoil`/`SetCoil` without a matching `RCoil`/`ResetCoil`, or vice versa. |
| `OZ003` | `WARNING` (`warning`) | **UnguardedMotionCommand:** `MC_MoveAbsolute`, `MC_MoveRelative`, `MC_MoveVelocity`, `MC_MoveJog`, or `MC_Home` whose `Execute` pin is neither wired in `<Wire>` `pcon_links` nor gated (missing/empty/`TRUE`/`1`). |
| `OZ004` | `WARNING` (`warning`) | **DuplicateFbInstanceDb:** Same FB instance DB (excluding `Inst#` placeholders) reused across multiple call sites. |
| `OZ005` | `INFO` (`note`) | **UnresolvedSymbolicReference:** Unresolved `Ref#...` placeholder on a pin operand. |
| `OZ006` | `WARNING` (`warning`) | **SclCaseMissingElse:** SCL `CASE ... OF` block missing an `ELSE` branch. |
| `OZ007` | `WARNING` (`warning`) | **SclUnboundedLoop:** SCL `WHILE TRUE`/`1` or `REPEAT ... UNTIL FALSE`/`0` loop lacking `EXIT` or `RETURN`. |
| `OZ008` | `INFO` (`note`) | **SclEmptyControlBlock:** Empty SCL `IF`, `ELSIF`, or `ELSE` branch (whitespace/comments only). |
