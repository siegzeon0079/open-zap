# Changelog

All notable changes to `open-zap` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.12.2] - 2026-12-30

### Security
- Blocked UTF-16/32 XML DTD bypasses and enforced symlink and size containment for directory inputs.

### Fixed
- Improved the Pages UI's `.plf` file acceptance, load-sequence guarding, and Pyodide MEMFS cleanup.

### Release Preparation
- Added bilingual Early Development (0.x) README notices and aligned package metadata and CLI version to `0.12.2`.

## [0.12.1] - 2026-12-30

### Security
- **Security Hardening (`Z9.1`):**
  - Added `validate_zip_member_path()` (rejecting `..` traversal, absolute paths, drive letters, and NUL bytes) inside `check_zip_limits()` in `src/open_zap/limits.py`.
  - Added `parse_xml_safe()` (rejecting `<!DOCTYPE`/`<!ENTITY` declarations on both `str` and `bytes` payloads) in `src/open_zap/limits.py` and wired it into `src/open_zap/scl.py`.
  - Added `sanitize_csv_cell()` in `src/open_zap/limits.py` (prefixing formula-leading `=`, `+`, `-`, `@`, `\t`, `\r` string cells with `'`, while preserving pure negative numeric values) and applied it to all CSV writers in `src/open_zap/sysmac_migration.py`.
  - Verified `.github/workflows/pages.yml` already uses the two-job `build` + `deploy` split with `concurrency: { group: "pages", cancel-in-progress: false }`, and `scripts/build_pages.py` already includes `rel="noopener noreferrer"` on `target="_blank"`.
  - Added focused unit tests in `tests/test_security_hardening.py`.

### Added
- **Parallel Local Sample Runner (`scripts/test_samples.py`):** Added pure-stdlib `ProcessPoolExecutor` sample-archive runner with `-j`/`--workers` (`--workers 1` sequential mode).

## [0.12.0] - 2026-12-28

### Added
- **S7-GRAPH `AddInfos` & `ident_source` (`Z5.1`):** Parsed `GraphStructure` metadata, `AddInfos` XML, and `ident_source` hint.
- **Multi-CPU `devices[]` Inventory (`Z5.2`):** Added metadata-only CPU devices inventory and `#tab-hw` table.
- **Technical Guides & README Sync (`Z11.2`, `Z5.3`):** Added `docs/ZAP_FORMAT.md` and `docs/ZAP_PROGRAMMING_GUIDE.md`, and documented `Z5.1`–`Z5.2` in bilingual READMEs.

## [0.11.1] - 2026-12-27

### Security
- **Bounded archive & zlib decompression caps (`src/open_zap/limits.py`):** Added `MAX_DECOMPRESSED_BYTES` (128 MiB), `MAX_ZIP_TOTAL_BYTES` (256 MiB), `MAX_ZIP_MEMBERS` (10,000), `MAX_ZIP_DEPTH` (3), `check_zip_limits()`, `read_zip_member_bounded()`, and `decompress_zlib_bounded()`, wired into `reconstruct_plf_blobs()` and `_load_from_zipfile()` (with nested ZIP depth limiting and running cumulative byte tracking) in `src/open_zap/extractor.py`.

## [0.11.0] - 2026-12-26

### Added
- **Expanded Built-In Instant Demo Library (`scripts/build_pages.py`):** Expanded the `DEMOS` dropdown from 3 to 5 clean-room MIT synthetic demos by adding:
  - **Packaging Cell (HMI + HW)** (`demos/packaging_cell_hmi.html`): Showcases S7-1500 (`6ES7 515-2AM02-0AB0`), ET 200SP (`6ES7 155-6AU01-0BN0`), SINAMICS S210 (`6SL3 210-5HB10-4UF0`), KTP700 Basic (`6AV2 123-2GB03-0AX0`), Technology Objects, multi-screen WinCC HMI SVG wireframes, watch-table tag addresses, and LAD lint diagnostics (`OZ001`–`OZ003`).
  - **Process PID (SCL + FB)** (`demos/process_pid_scl.html`): Multi-block SCL + LAD project with structured `CASE`/`FOR`/`IF` logic, `PID_Compact` call, rich tag cross-references, and Sysmac Migration + PLCopen XML export.
- Updated `tests/test_html_and_ui.py` to verify all 5 demo HTML files, `#demo-select` options, and rendered Hardware/HMI/SCL sections.

## [0.10.0] - 2026-12-26

### Changed
- **Unified ISA-101 Outer Shell Dropdowns (`scripts/build_pages.py`):** Replaced the demo button strip and export button strip with two canonical `.shell-select` dropdowns (`#demo-select` left with muted uppercase `DEMOS` label, centered `flex: 1; min-width: 240px` click-to-select dropzone, and reset-on-change `#export-select` right in `#2563EB` when enabled) with full Light/Dark and EN/ES parity.
- Synced `docs/design_guidelines.md` (Section 2 outer shell 3-part toolbar & `.shell-select` contract) byte-for-byte from `open-smc2`.

## [0.9.2] - 2026-12-26

### Fixed
- **MLFB Extraction & Deduplication (Real Archives):** Updated `extract_hardware_mlfbs()` in `src/open_zap/extractor.py` to filter out wildcard/family mask MLFBs containing `"xx"` (case-insensitive) or `"*"` and normalize MLFB spacing/hyphens into canonical uppercase form before deduplicating.
- Added unit tests in `tests/test_hardware_3g.py` covering wildcard mask filtering and spaced/unspaced MLFB deduplication.

## [0.9.1] - 2026-12-26

### Fixed
- **Pre-1.0 Stabilization & Ruff Hygiene:** Resolved all `ruff check src tests` findings (0 errors) with zero visual/SVG/parser behavior changes.
- **CLI `--version` Parity:** Added `-V` / `--version` flag in `cli.py` (without requiring positional `inputs`) and added `tests/test_cli_version.py`.
- **Packaging Metadata:** Aligned `requires-python = ">=3.11"` and added `"Development Status :: 4 - Beta"` classifiers in `pyproject.toml`.
- **README Refresh:** Updated Python badge/requirement to `>=3.11`, removed stale `v0.6.13` callout, and refreshed feature summary to reflect `v0.9.x` capabilities.

## [0.9.0] - 2026-12-26

### Changed
- **Hardware, Motion & Device Inventory (Section 3g):** Replaced the 3 bullet-list cards in **Hardware & TOs** (`#tab-hw`) with a single flush `.card` containing stacked Section 3g tables (`DEVICES & MODULES`, `DRIVES, AXES & TECHNOLOGY OBJECTS`, `HMI INVENTORY`), top toolbar strip (`filter` + `Download hardware.csv`), EN/ES i18n, and source-only empty state.
- Added `classify_mlfb()` auto-classification (`6ES7` → `CPU`/`I/O`, `6SL3` → `DRIVE`, `1FK2` → `MOTOR`, `6AV2`/`6AV6` → `HMI`, `6GK7` → `CP`) with neutral slate `CATEGORY` badges.
- Added `tests/test_hardware_3g.py` and synced `docs/design_guidelines.md` (added Section 3g) byte-for-byte from `open-smc2`.

## [0.8.1] - 2026-12-26

### Fixed
- **Dark-Mode Inline Table Badges (Section 3e):** Applied canonical Light & Dark ISA-101 overrides to `.badge`, `.badge.sev-error`, `.badge.sev-warn`, `.badge.sev-info`, and `.badge.badge-neutral` so `write_only`, `read_only`, `WARNING`, and `ERROR` badges stay crisp in Dark mode.
- **PLCopen XML & Sysmac Migration Panel Parity (Section 3f):** Added neutral `TC6 XML (tc6_0201)` badge and primary `#2563EB` `Download` button on `plcopen.xml`; styled active Sysmac file switcher button with solid `#2563EB` / `#FFFFFF` and added primary `#2563EB` `Download` button beside `Copy`.
- Synced `docs/design_guidelines.md` byte-for-byte from `open-smc2`.

## [0.8.0] - 2026-12-26

### Changed
- **ISA-101.01 Data Tables Standardization (Section 3e):** Fixed `<th>` Dark background from `#2D3540` to `var(--bg-surface)` (`#252B33`), standardized `<th>` (`11px` / `700` / UPPERCASE / `0.04em` / `7px 10px`) and `<td>` (`13px` / `7px 10px`, no zebra striping, `#F7F8FA`/`#333C48` row hover), fixed table link colors (`#1D4ED8` Light / `#93C5FD` Dark), `tabular-nums` on numeric columns, and flush `#tab-xref`/`#tab-lint` cards with `8px 12px` toolbar strip.
- Synced `docs/design_guidelines.md` (added Section 3e) byte-for-byte from `open-smc2`.

## [0.7.0] - 2026-12-26

### Changed
- **Milestone Alignment & Strict SemVer 2.0.0:** Aligned `open-zap`, `open-awl`, and `open-smc2` at **`v0.7.0`** marking completion of the ISA-101.01 + IEC 61131-3:2013 (Ed. 3) graphical visualizer parity milestone (sharp `rx="0"` logic boxes & SFC steps, uppercase `EN`/`ENO`, attached Table 42 `[ Qualifier | Action ]` blocks, implicit downward flow, solid upward loop-back arrows, `2×` HiDPI `Copy PNG`, and `export.zip` SVG bundles), and adopted strict SemVer 2.0.0 going forward.

## [0.6.26] - 2026-12-26

### Changed
- **IEC 61131-3 Graphical Strictness (`Z6.27`):** Uppercased `EN` / `ENO` pin labels (`_fmt_pin_label()` and hardcoded `ENO`) and changed FB/FN/FBD logic boxes to sharp square corners (`rx="0"`) in `src/open_zap/svg_renderer.py`; updated `src/open_zap/graph.py` SFC diagrams to sharp `rx="0"` step rectangles, implicit downward flow without arrowheads, solid upward loop-back links with arrowheads, and attached Table 42 `[ Qualifier | Action ]` blocks to the right of each step.

## [0.6.25] - 2026-12-26

### Changed
- **Visualizer Typography Parity (`Z6.26`):** Locked `.copy-png-btn` / `.copy-active-png-btn` (and `.code-toolbar .btn` / `.nw-actions .btn`) to `font-family: inherit; font-size: 12px; font-weight: 600; line-height: 1.2; padding: 5px 10px; border-radius: 4px;`, and updated `graph.py` SFC font scale to `11.5px` (`600` / `700` initial step) for step labels and `10.5px` (`500`) for transition/action/badge labels.

## [0.6.24] - 2026-12-26

### Fixed
- **SVG Viewport Cropping & Internal LAD Power Rail Alignment (`Z6.25`):** Updated inline `.nw-svg-wrap svg` cropping to update `height` alongside `viewBox` (`data-orig-viewbox` and `data-orig-height` saved and restored in `copySvgAsPng()`); in `svg_renderer.py`, removed the unused `_GUTTER_W = 42` left margin on single-network LAD rendering (`left_rail_x = 24.0`), computed `svg_w = max(natural_w, 960.0)` before setting `right_rail_x = svg_w - 24.0` so trailing coils align flush to the right power rail (`936.0` on a `960` canvas), and adjusted vertical rung padding to `_RUNG_PAD_TOP = 18`, `_RUNG_PAD_BOT = 14`.

## [0.6.23] - 2026-12-26

### Changed
- **ISA-101.01 Graphical Visualizer Parity (`Z6.24`):** Standardized `svg_renderer.py` to `var(--svg-*)` CSS custom properties with Light fallbacks, uniform neutral-slate FB/FN boxes, `2.5px` rails, `11.5px` operand/title, `10.5px` pin/instance, `#2563EB`/`#60A5FA` modifiers (removing alarm red), `MIN_LAD_WIDTH = 960`, compact vertical rhythm (`14px`/`12px`/`56px`), and `<g class="svg-hdr">` cropped inline; replaced per-card `Copy SVG` + `Download` with single `2×` HiDPI `Copy PNG` (`copySvgAsPng()`, hidden when `ST` is active on network cards); standardized `graph.py` SFC palette to neutral slate with `#2563EB` reserved strictly for the Initial Step double border; added `export.zip` button and full individual SVG bundling in `scripts/build_pages.py`.

## [0.6.22] - 2026-12-26

### Changed
- **Canonical Viewer Pane Header Bar (`Z6.23`):** Aligned `.nw-head` and `.code-toolbar` (`padding: 8px 14px; min-height: 44px; background: var(--bg-surface); border-bottom: 1px solid var(--border);`), UI sans-serif `.nw-id` / `.code-title` (`14px`, `700`), neutral-slate `.nw-nid` / `.nw-lang` / `.meta-pill` (`11px`, `600`, `2px 7px`, `4px` radius), `.nw-head .view-toggle-btn` (`4px 9px`), and added `[data-theme="dark"] .code-toolbar .btn-primary, [data-theme="dark"] .nw-actions .btn-primary` (`#2563EB` / `#FFFFFF`) so Dark mode Download buttons never get overridden to gray in `src/open_zap/html_dossier.py`.

## [0.6.21] - 2026-12-26

### Changed
- **Canonical Text Code Visualizer & SCL/ST Syntax Highlighting (`Z6.22`):** Aligned `pre.code-box` (`#F1F3F6`/`#1E242B` Light, `#161A20`/`#E2E6EC` Dark, `font-family: ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace; font-size: 13px; line-height: 1.5; padding: 12px 14px;`), added single-pass stdlib `_highlight_scl_st()` with ISA-101.01 token classes (`.hl-kw`, `.hl-cmt`, `.hl-num`, `.hl-str`, `.hl-op`), and aligned `.code-toolbar .btn` / `.nw-actions .btn` `Copy`/`Download` buttons (`12px`, `600`, `padding: 5px 10px;`, `4px` radius) in `src/open_zap/html_dossier.py`.

## [0.6.20] - 2026-12-26

### Changed
- **Canonical Classic Tab Bar & Bulk View Toggle (`Z6.21`):** Aligned `.tab-btn` (`font-family: inherit; font-size: 13px; font-weight: 600; line-height: 1.3; padding: 8px 12px; border-bottom: 2px solid transparent;`), `.tab-btn.active` (Light `#1D4ED8`, Dark `#93C5FD`, `2px solid #2563EB`), and `.view-toggle-btn` (`font-family: inherit; font-size: 12px; font-weight: 600; padding: 3px 8px; background: var(--bg-elevated); color: var(--ink-primary);`, active `#2563EB` / `#FFFFFF`) in `src/open_zap/html_dossier.py`.

## [0.6.19] - 2026-12-26

### Changed
- **Canonical Block Explorer Rows, Hover, Active, Font & Badges (`Z6.20`):** Locked `.explorer-item` to `font-family: inherit; font-weight: 400;`, removed `mono` from `.explorer-name` spans, added Light `#F7F8FA` / Dark `#333C48` hover states and active+hover states (`#DBEAFE`/`#1D4ED8` light, `rgba(37, 99, 235, 0.24)`/`#E2E6EC` dark), and added scoped ISA-101 neutral-slate `.explorer-item .badge` styles (`11px`, `600`, `#CBD5E1` dark) in `src/open_zap/html_dossier.py` matching `open-awl` `v0.6.19` and `open-smc2` `v0.5.8`.

## [0.6.18] - 2026-12-26

### Changed
- **Clean Block Explorer Rows (`Z6.19d`):** Removed `border-bottom: 1px solid var(--border);` from `.explorer-item` and the `.explorer-item:last-child` rule in `src/open_zap/html_dossier.py` so only the `.explorer-hdr` divider and the active row highlight / `3px solid #2563EB` left bar appear.

## [0.6.17] - 2026-12-26

### Changed
- **Block Explorer Typography Parity (`Z6.19c`):** Updated `.explorer-hdr` `letter-spacing` from `0.04em` to `0.05em` and `.explorer-item` `font-size` from `12.5px` to `13px` in `src/open_zap/html_dossier.py` to match `open-awl` `v0.6.17` and `open-smc2` `v0.5.7`.

## [0.6.16] - 2026-12-26

### Fixed
- **FBD Box Header Title Contrast (`Z6.19b`):** Added `.fn-title` to the `.fn-def` SVG CSS rules in `src/open_zap/svg_renderer.py` so FBD box header titles (`Contact`, `>=1`, `=`) render in `#E2E6EC` in Dark Mode and `#1E242B` in Light Mode instead of defaulting to black.

## [0.6.15] - 2026-12-25

### Fixed
- **ISA-101 Neutral Slate FBD Boxes & Unified Dark SVG Shades (`Z6.19`):** Replaced legacy teal/green FBD box and rung-title colors in `src/open_zap/svg_renderer.py` with canonical ISA-101 neutral slate (Light: `#FFFFFF` body, `#E2E8F0` header, `1.5px` `#525D6B` stroke, `#1E242B` text; Dark: `#252B33` body, `#333C48` header, `1.5px` `#98A2B3` stroke, `#E2E6EC` text), and aligned the dark SVG `44px` header strip (`#252B33` with `#38414D` divider) and body `.bg` (`#2D3540`) to match `open-smc2`.
- **Dark Block Explorer Contrast & Header Padding (`Z6.19`):** Updated `[data-theme="dark"] .explorer-item.active` text color in `src/open_zap/html_dossier.py` to `#E2E6EC` (keeping `rgba(37, 99, 235, 0.24)` background and `3px solid #2563EB` left border) and tightened `header.topbar` padding from `12px 18px` to `8px 18px`.

## [0.6.14] - 2026-12-25

### Fixed
- **Dark SVG Test Assertions & ES Footer Overflow (`Z6.18b`):** Updated the remaining `#0b1120` dark-SVG background assertions in `tests/test_offline_extractor.py` and `tests/test_svg_renderer.py` to match the canonical ISA-101 dark slate `#252B33` fill emitted by `src/open_zap/svg_renderer.py`, and added `max-width: 100%; overflow: hidden; text-overflow: ellipsis;` to `footer` in `scripts/build_pages.py` to prevent the single-line Spanish disclaimer from overflowing `1368×768`.

## [0.6.13] - 2026-12-25

### Added
- **ISA-101 Compact Sidebar Layout (`Z6.18`):** Added `Classic | Compact` (`Clásico | Compacto`) segmented header toggle (`open_zap_layout` persistence + `open-zap-layout` iframe sync on toggle and `load`) in `scripts/build_pages.py` and the matching `.compact-shell` / sticky `220px` `.compact-sidebar` / uncapped `.compact-main` / `.kpi-grid` layout in `src/open_zap/html_dossier.py`.
- **Canonical Design Guidelines Parity (`Z6.18`):** Upgraded `EN | ES` to a grouped 2-segment toggle matching `Classic | Compact` (`#2563EB` / `#FFFFFF` active), aligned `.privacy-pill`, `.demo-btn`, and `.export-btn` styling, applied ISA-101.01 desktop typography scale and canonical `26px` KPI/severity indicator pills (Light & Dark `#FCA5A5` / `#FCD34D` / `#93C5FD`), tightened ES header labels for zero horizontal overflow at `1368×768`, and updated dark-theme SVG canvas fills in `src/open_zap/svg_renderer.py` to ISA-101 dark slate (`#252B33` / `#1E242B`).

## [0.6.12] - 2026-12-25

### Changed
- **Canonical `44px` ISA-101 SVG Header Strip (`Z6.17`):** Replaced the tall dark-navy banner and duplicate inner teal header in single-network LAD and FBD SVGs (`src/open_zap/svg_renderer.py`) with the canonical `44px` ISA-101 header strip (`#E8EEF5` light / `#2D3540` dark, `1px` `#CFD5DE` / `#38414D` divider, `#1E242B` / `#E2E6EC` title left, solid `#2563EB` `LAD`/`FBD` pill right) matching `open-awl` and `open-smc2`.
- **Full-Height Block Explorer Sidebar (`Z6.17`):** Updated `.explorer-layout` to `align-items: stretch; min-height: 520px;` and `.explorer-sidebar` to `min-height: 520px;` (`src/open_zap/html_dossier.py`) so the left sidebar stretches cleanly alongside the detail pane.
- **Single-Row Utility Bar at `1368×768` (`Z6.17`):** Tightened demo pill labels (`Servo (LAD)`, `Conveyor (SCL)`, `Packaging (SFC)`), button padding, and dropzone width in `scripts/build_pages.py` so all 6 export pills stay on one single horizontal row at `1368×768` and `1920×1080`.

## [0.6.11] - 2026-12-25

### Changed
- **Modern Block Explorer Master-Detail Layout (`Z6.16`):** Upgraded `Ladder` and `SCL Blocks` tabs in `src/open_zap/html_dossier.py` to the canonical 2-column Block Explorer workspace (`260px` sidebar + detail pane, `--bg-canvas` `12px` gutter, soft ISA-101 `--accent-active-bg` active row tint, compact single-item detail header with primary `#2563EB` `Download` button, right-aligned `Default | All LAD | All FBD | All ST` switcher scoped to logic tabs, and uncapped `main` width).
- **Locked `100vh` Pages Shell (`Z6.16`):** Locked `scripts/build_pages.py` outer shell to `height: 100vh; overflow: hidden;` with `flex-shrink: 0` `<header>`, single-row `flex-wrap: nowrap` utility bar, slim single-line `<footer>`, and internal `#dossier-frame` scroll (`min-height: 0`).

## [0.6.10] - 2026-12-25

### Added
- **OpenPLC/Beremiz-Ready PLCopen TC6 XML (`Z6.15`):** `src/open_zap/plcopen.py` now emits `<configuration name="Config0"><resource name="Res0"><task name="MainTask" priority="0" interval="T#20ms"><pouInstance name="Inst0" typeName="<entry_pou>"/></task></resource></configuration>` (preferring `OB1` / `Main` / first `program` POU), sanitizes & deduplicates `<pou>` and `<globalVars>` IEC 61131-3 identifiers (preserving original names in `<documentation>`), normalizes `<globalVars>` addresses to strict IEC format (`%IX`, `%QX`, `%MX`, `%IB/%IW/%ID`, `%QB/%QW/%QD`, `%MB/%MW/%MD`) while skipping block-table/non-IEC addresses, pretty-prints with `ET.indent(tree, space="  ")`, and defaults `productVersion` to `open_zap.__version__`.
- **Wide-Monitor (`1920px+`) Responsive LAD SVG Layout (`Z6.15`):** `src/open_zap/svg_renderer.py` now emits `class="logic-svg lad-svg"` on LAD SVGs (`width <= 1600`), `class="logic-svg lad-svg wide-svg"` when `width > 1600`, and `class="logic-svg fbd-svg"` on FBD SVGs. `src/open_zap/html_dossier.py` CSS fills `100%` width for `.lad-svg`, scrolls horizontally at 1:1 scale for `.lad-svg.wide-svg` (`max-width: none`), and caps `.fbd-svg` at `max-width: 100%`.

## [0.6.9] - 2026-12-24

### Added
- **TIA Portal DB Inventory & Start-Value Decoding (`Z6.13.1`–`Z6.13.2`):** Inventories offline TIA Portal DB objects from `<AufDBBlock>`/`<DepDBBlock>` records in `<IdentXmlPart>` and decodes `<Root>` interface `<Member>` declarations plus `<Values><V p="..." v="..."/></Values>` start values, including nested structs, array paths, `StdO`/`Offsets`, `Remanence`, `Accessibility`, and `RID` type mapping. Online snapshots/actual values are not stored offline in `PEData.plf`.
- **DB Reporting & Bilingual Release Sync (`Z6.13.3`):** Added **Data Blocks & Start Values** sections to bilingual HTML dossiers and Markdown reports, optional `db_values.csv` Sysmac export, synchronized bilingual documentation, and raised documented test count to 97.

## [0.6.8] - 2026-12-24

### Added
- **1-to-1 HMI Widget Captions & Multi-Page Runtime Text (`Z6.12.1 -> Z6.12.2 -> Z6.12.2b -> Z6.12.3`):** Joined `PEData.plf` widget self-handles and `TextFieldText` / `FormattedText01` caption records 1-to-1 by widget OID with append-only last-wins deduplication. Reassembled consecutive 128 KB `RtData.plf` `r_blobs` for multi-page `\x05Start` text stores, resolved text IDs through runtime directories and payload records, and linked runtime button/output text to widget records. Rendered captions on SVG wireframes with `<title>` tooltips and exposed the joined text in HTML dossier output and the Markdown `Caption` column.

### Changed
- **HMI Binary Framing Documentation & Bilingual Release Sync (`Z6.12.3`):** Permanently documented the verified `PEData.plf` caption/OID and `RtData.plf` multi-page text framing in `docs/ARCHITECTURE.md`, synchronized `README.md`, `README.es.md`, and `TODO.md`, and cut `v0.6.8`.

## [0.6.7] - 2026-12-24

### Added
- **Per-Screen HMI Layouts & Multi-Screen SVG Wireframe Selector (`Z6.11.2`):** Extended `extract_hmi_inventory(plf, rt_plf)` in `extractor.py` to add deterministic `screen_layouts` (`[{"name", "width", "height", "widgets"}]`) — preferring compiled `RtData.plf` `SCREEN` (`0x0007`) / `VIEW_*` relational tables (with real panel dimensions and standalone `RtData.plf` support) and falling back to `PEData.plf` `05 10 cb 00` parent-screen handles (`02 20 b0 00` / `27 20 cb 00`) deduplicated by `(parent_handle, name)` keeping the last revision. Added `render_hmi_screen_wireframes()` in `hmi_svg.py` (re-exported from `open_zap`) and wired a segmented multi-screen selector bar into the `html_dossier.py` HMI Screen Wireframe Preview card with per-screen Copy SVG / Download `<screen>_wireframe.svg`.

### Changed
- **Bilingual Docs Sync & Release (`Z6.11.3`):** Synced `README.md`, `README.es.md`, and `docs/ARCHITECTURE.md` with per-screen HMI layout extraction, `render_hmi_screen_wireframes()`, the multi-screen SVG wireframe selector, and `v0.6.7`.

## [0.6.6] - 2026-12-24

### Added
- **ISA-101 SVG HMI Screen Wireframe Preview (`Z6.10.3`):** Added `render_hmi_wireframe_svg()` (`src/open_zap/hmi_svg.py`, re-exported from `open_zap`) rendering positioned `widget_details` (`Button`, `Circle`/`Ellipse`, `TextField`/`IOField`/`SymbolicIOField`, and fallback classes) with `<title>` tooltips and ISA-101 CSS variables that adapt to light/dark themes and standalone downloads. Embedded the **HMI Screen Wireframe Preview** card with bilingual EN/ES labels and **Copy SVG** / **Download `.svg`** controls inside the Hardware/HMI tab of `html_dossier.py`.
- **HMI Button Captions, Widget Geometry & HMI↔PLC Tag Links (`Z6.10.2`):** Extended `extract_hmi_inventory(plf, rt_plf)` in `extractor.py` to parse `FormattedText01` button captions (`button_captions` + `text_field_captions` alongside combined `captions`), variant-B `ScreenView!` screen names at `after[32:]`, pixel-exact `left`/`top`/`width`/`height` widget geometry from both `PEData.plf` (`after[36/44/48/52]`) and `RtData.plf` (`01 50 <L,T,R,B>`), and `link_hmi_tags_to_plc_networks()` cross-referencing `hmi_tags` against PLC network operands (`plc_tag_links`). Rendered `Bounds (L, T, W×H)`, button captions, and the HMI ↔ PLC table in Markdown reports and the bilingual EN/ES HTML dossier.

## [0.6.5] - 2026-12-24

### Added
- **Structured WinCC HMI Extraction & Dossier Rendering (`Z6.9.2`):** Extended `extract_hmi_inventory(plf, rt_plf)` in `extractor.py` to keep `has_hmi_runtime_file`/`screens`/`widgets` backward-compatible while adding `widget_details` (`{"name", "class"}` from `PEData.plf` `<Class>!` records), custom/non-English `ScreenView!` screen names, `u32`-length-prefixed `TextFieldText` `captions`, `RtData.plf` `GeneratorHmiTag` `hmi_tags`, UTF-16LE runtime widget names, and `popup_screens` counts. Updated `render_markdown_report()` and `html_dossier.py` (with bilingual EN/ES labels) to render structured HMI tables, popup counts, captions, and tags when present.

### Fixed
- **HMI `ScreenView!` Author & Toolbox Default Filtering (`Z6.9.3`):** Tightened `_extract_pe_hmi_objects()` in `extractor.py` to require a preceding `len+1`-prefixed author field (preventing unnamed `ScreenView!` records from leaking author usernames into `screens`) and filtered generic un-numbered WinCC toolbox template names (`Alarm view`, `I/O field`, `Recipe view`, `Symbolic I/O field`, `Text field`, `Trend view`, etc.) from `widget_details` / `widgets`.

## [0.6.4] - 2026-12-24

### Added
- **Standalone `RtData.plf` HMI Runtime Backup Support (`Z6.8.1c`):** Extended `_load_from_zipfile()`, `load_project_inputs()`, and `process_loaded_project()` in `extractor.py` to load HMI-only backups containing `RtData.plf` without `PEData.plf` (`hmi_only=True`, `tia_version="unknown (HMI runtime backup)"`), extracting `hmi_inventory` and generating reports / HTML dossiers cleanly with 0 PLC networks.
- **Bilingual Clean-Room Trademark Disclaimer Footer & Iframe Dedup (`Z6.7.9`):** Added a compact bilingual EN/ES `<footer>` covering Siemens AG, OMRON Corporation / Sysmac Studio, and PLCopen trademarks to both `scripts/build_pages.py` and `open_zap.html_dossier`, with `.in-iframe footer { display: none; }` and a `window.self !== window.top` boot guard so the inner dossier footer is hidden inside the Pages iframe.

### Fixed
- **Empty `<ORef/>` & Dangling `<OCon>` `Ref#` Accounting (`Z6.8.1c`):** In `parse_flgnets()` (`extractor.py`), treated unconnected `<ORef UId="..."/>` placeholders (no `RefId`) as `OpenCon` instead of emitting fake `Ref#<uid>` tokens, and incremented `total_refs` for genuinely dangling `<OCon>` references without a matching `<ORef>` so `resolution_pct` is never masked behind a false `100.0%`.
- **TIA V13 SP1 `PEData.plf` Block Call Resolution (`Z6.8.1`):** Added a clean-room fallback binary Ident record parser (`parse_v13_binary_idents()`) in `extractor.py` (invoked when `<IdentXmlPart>` XML is absent) and direct child `<ORef>` resolution on `<LRef>` and `<CRef CallType="GlobalCall">`, resolving TIA V13 SP1 instruction, user FB, and instance DB call names while preserving honest `Block#<ref_id>` fallbacks for genuinely unnamed references.
- **IEC Timer/Counter Row-0 Pin Alignment (`Z6.7.8`):** Pinned primary power-flow pins (`IN`/`CU`/`CD`/`CLK`/`S`/`S1` and `Q`/`QU`/`QD`/`OUT`) to row 0 above `PT`/`PV`/`ET`/`CV` in `svg_renderer.py` (`_split_block_pins()` / `_render_rung_svg()`) for straight horizontal power flow.
- **Comparator `pre`/`out` Row-0 Alignment (`Z6.7.7`):** Omitted synthetic `EN`/`ENO` and pinned `pre` / `out` to row 0 in `svg_renderer.py` (`_split_block_pins()` / `_render_rung_svg()`) so LAD comparators pass power straight across row 0 above `in1`/`in2`.
- **LAD FB Consecutive Wired Pin Spacing (`Z6.7.6`):** Added `_WIRED_PIN_GAP = 48.0` and per-pin `in_pin_offsets` in `svg_renderer.py` (`_measure_node()` / `_render_rung_svg()`) plus a 44 px snap guard so consecutive wired FB input pins and their upstream contacts never overlap, and FB box/rung heights expand cleanly.
- **GRAPH SFC Jump-Back Edge Routing (`Z6.7.5`):** Routed transition-originating jump-back edges downward (`y1 + 4` to `y1 + 20`) below transition labels before turning into the right return gutter in `graph.py`, with bottom `viewBox` clearance.
- **Theme Persistence & Pages Demo Cache-Busting (`Z6.7.4`):** Persisted `open_zap_theme` in `localStorage` across both `scripts/build_pages.py` and standalone `html_dossier.py`, and added `?v=<hash>` cache-busting query parameters to instant demo iframe URLs.
- **GRAPH SFC SVG Dark-Mode CSS Tokens (`Z6.7.3`):** Aligned `.oz-g-*` CSS custom properties in `graph.py` (`to_svg()`) with `html_dossier.py` ISA-101 tokens (`--bg-surface`, `--bg-elevated`, `--bg-canvas`, `--border`, `--ink-secondary`, `--accent-warn`), removing stale `--bg-panel`, `--bg-card`, `--border-strong`, and `--border-subtle` references.

## [0.6.3] - 2026-12-24

### Added
- **Global `Default | All LAD | All FBD | All ST` Toolbar Switcher (`Z6.7.1`):** Added a segmented bulk view switcher in the `html_dossier.py` header controls (visible when LAD or FBD networks exist) with `data-default-view` restoration, independent per-card override clearing, and bilingual EN/ES labels/tooltips.
- **Native IEC ST for Real-Corpus LAD & FBD Blocks (`Z6.6.2`):** Extended `sysmac_migration.py` to translate LAD `Add`/`Sub`/`Mul`/`Div`/`Mod`, `Convert`, `LIMIT` (plus `MIN`/`MAX`/`SEL`/`MUX` standard IEC exemptions), `PBox`/`NBox` (`R_TRIG`/`F_TRIG`), `ResetIECTimerCoil`, and inline `Not` natively, and upgraded `_translate_fbd_network()` to emit `Math`, `Move`, `Convert`, `LIMIT`, standard IEC timer/counter/edge/latch FBs, and `Call` blocks cleanly with `<inst>.Q` downstream references instead of spurious `Unterminated FBD expression` comments.

### Changed
- **Clean-Room Screenshot & Bilingual Docs Sync (`Z6.7.2`):** Refreshed `docs/assets/isa101_web_ui.png` from the clean-room `ServoStation_Demo` dossier showing the global `Default | All LAD | All FBD | All ST` toolbar switcher and per-card `LAD | FBD | ST` controls, and synced `README.md`, `README.es.md`, and `docs/ARCHITECTURE.md`.

## [0.6.2] - 2026-12-24

### Added
- **Cross-Rendering `force_mode` & `render_network_st()` (`Z6.4.1`):** Added `force_mode` (`None` | `"lad"` | `"fbd"`) to `render_network_svg()` in `svg_renderer.py` (with static-pin `O`/`OR` box handling for rail-less FBD-to-LAD rendering) and exposed `render_network_st()` from `sysmac_migration.py` / `open_zap`.
- **Toggleable `LAD | FBD | ST` Network Viewer (`Z6.4.2`):** Added per-network segmented `LAD | FBD | ST` view switchers in `html_dossier.py` for both Ladder (defaults to `LAD`) and FBD (defaults to `FBD`) cards, pre-rendering light/dark LAD & FBD SVGs plus ST text with dynamic Copy/Download (`_lad.svg`, `_fbd.svg`, `.st`), bilingual EN/ES tooltips, and preserved symbol-chip/search filtering.

### Fixed
- **Standard IEC 61131-3 FB Recognition (`Z6.4.3`):** Recognized standard IEC FBs (`TON`, `TOF`, `TP`, `CTU`, `CTD`, `CTUD`, `R_TRIG`, `F_TRIG`, `SR`, `RS`) in `sysmac_migration.py` so they no longer emit false `Map vendor FB` TODOs, added `cv`/`qu`/`qd` to `_OUTPUT_PIN_HINTS` for `=>` ST output binding, and expanded `_BOOL_PINS`/`_DINT_PINS` for clean timer/counter type inference.
- **Unconditional GRAPH Transitions (`Z6.3.1`):** Labeled bare `Powerrail -> TrCoil` GRAPH transition networks with zero upstream condition elements as `"TRUE"` in `graph.py` so unconditional transitions display clearly in GRAPH SVGs, Markdown, and Sysmac `CASE` ST.

## [0.6.1] - 2026-12-24

### Fixed
- **`<CRef>` User FB/FC Call Extraction (`Z6.1c.1`):** Parsed `<CRef>` (`<CodeBlock>` + optional `<Instance>`) inside `<FlgNet>` in `extractor.py` alongside `<LRef>` so user FB/FC block calls render cleanly across LAD/FBD SVGs, Sysmac ST, and PLCopen XML.
- **FBD SVG Dynamic Margins & Staggered Routing (`Z6.1c.2`):** Added dynamic left/right label clearances, per-element box widths, `fb-inst` instance headers, and staggered orthogonal `mid_x` wire channels in `render_fbd_network_svg()`.
- **FBD Connected-Component Banding & `ENO`/`out` Separation (`Z6.1c.3`):** Partitioned independent FBD chains into horizontal bands with dashed separators and separated `eno` wires from bound `out` operand labels.
- **FBD Schematic Polish (`Z6.1c.4`):** Added concentric fan-in `mid_x` nesting, pin-exact 1-to-1 straight wire alignment, and top/bottom skip-column (`dst_col > src_col + 1`) detour corridors.
- **Standalone GRAPH SVG Dimensions (`Z6.1c.5`):** Emitted explicit numeric `width` and `height` attributes alongside `style="max-width:100%;height:auto"` on GRAPH SVGs in `graph.py` so downloaded `.svg` files open at full native resolution instead of the `300x150` fallback.

## [0.6.0] - 2026-12-24

### Added
- **Native IEC 61131-3 FBD / `FBD_CLASSIC` Support (`Z6.1`):**
  - Preserved `FBD` / `FBD_CLASSIC` network language in `simaticml.py` alongside `extractor.py`.
  - Added `is_fbd_network()` and `render_fbd_network_svg()` in `svg_renderer.py` (with automatic dispatch from `render_network_svg()`), rendering rail-free IEC 61131-3 rectangular gate/coil boxes (`&`, `>=1`, `=1`, `NOT`, `=`, `/=`, `S`, `R`), inversion bubbles (`negated_pins`), dynamic height for `in1`..`in6`+, midline `Coil.out` chains, direct single-`Coil` boxes, and orphan gates. Writes per-network SVGs to `svg/fbd/fbd_XX.svg`.
  - Added a dedicated **FBD** tab in `html_dossier.py` (skipping empty FBD networks, with SVG copy/download buttons) and `fbd_count` tracking in `web_ui.py`.
  - Added `_translate_fbd_network()` in `sysmac_migration.py` (`A`/`O`/`X`/`NOT`/`negated_pins`, direct/negated single `Coil`, midline `Coil.out` chains, and `(* Unterminated FBD expression: ... *)` comments for orphan gates).
  - Added `<FBD>` POU export (`_emit_fbd_pou()`) in `plcopen.py` with `<inVariable>`, `<block>`, `<outVariable>`, and `negated="true"` pins/outputs.
  - Added synthetic unit tests in `tests/test_fbd.py`.
  - Verified full-pipeline execution across 28 real TIA Portal V13 SP1–V21 archives (51/51 FBD SVGs, 51 PLCopen `<FBD>` bodies, 17 GRAPH SFCs, 26 SCL blocks, 279 pure LAD networks, zero regressions) and synced bilingual documentation (`Z6.2`).

## [0.5.2] - 2026-12-24

### Added
- **Architecture, Contributing, Security & Issue Templates (`Z5.5`):**
  - Added `docs/ARCHITECTURE.md`, `CONTRIBUTING.md`, `SECURITY.md`, `.github/ISSUE_TEMPLATE/bug_report.md`, and `.github/ISSUE_TEMPLATE/feature_request.md`, and linked them from `README.md` and `README.es.md`.

### Fixed
- **GRAPH SVG Unescaping & TIA Step/Transition Numbering (`Z5.7`):**
  - Unescaped `<\/` back to `</` in `html_dossier.py` `.copy-svg-btn` and `.dl-btn` handlers when reading from `<script type="text/plain">` targets so downloaded/copied GRAPH SVGs remain valid XML.
  - Added `_resolve_graph_item_number()` in `graph.py` to derive TIA `Step` and `Transition` numbers from `Number`, `No`, or `UId` offsets (`100000` / `200000`) in both `parse_graph_structure_xml()` and `parse_simaticml_graph_xml()`, fixing disconnected SVG layouts and `CASE` transition targets in `sysmac_migration.py`.
- **GRAPH Internal Coil Filtering & Clean Sysmac ST (`Z5.6`):**
  - Tagged `<FlgNet>` networks containing `TrCoil`, `SvCoil`, or `IlCoil` with `"is_graph_internal": True` in `extractor.py` and `simaticml.py` (while keeping `"is_graph_transition": True` for `TrCoil` and retaining all networks in `data["networks"]` for `xref.py`).
  - Added `is_graph_internal_network()` and native IEC coil glyphs for `SvCoil` (`---( V )---`) and `IlCoil` (`---( C )---`) in `svg_renderer.py`; excluded all GRAPH internals from pure LAD SVGs (`network_XX.svg`, `ladder_all.svg`), `html_dossier.py`, and `web_ui.py` (also skipping empty networks in Ladder counts/cards).
  - Updated `sysmac_migration.py` to skip empty and `is_graph_internal_network()` rungs (no `TrCoil_Inst_*`/`SvCoil_Inst_*`/`IlCoil_Inst_*`), translate IEC comparators (`Gt`, `Lt`, `Ge`, `Le`, `Eq`, `Ne`) as inline ST expressions (`(a > b)`), and emit `CASE <block>_Step OF ... END_CASE;` ST state machines for `graph_blocks` with `<block>_Step` (`INT`) registered in `local_variables.csv`.

## [0.5.1] - 2026-12-24

### Fixed
- **Python 3.11 f-string Compatibility & Pages Cache-Busting (`Z5.3.1`):**
  - Hoisted f-string expressions in `html_dossier.py` into local variables for Python 3.11 compatibility.
  - Added an 8-char SHA-256 `?v=<hash>` query parameter and `{ cache: "no-store" }` to `fetch("./open_zap.zip")` in `scripts/build_pages.py`.

### Added
- **Separated LAD / GRAPH SFC / GRAPH Transition SVGs & `open-awl` GUI Parity (`Z5.3`):**
  - Tagged `<FlgNet>` networks containing `Gate="TrCoil"` with `"is_graph_transition": True` (kept in `data["networks"]` for full `xref.py` indexing).
  - Rendered `TrCoil` as a native IEC transition coil `---( # )---` instead of a generic FB box in `svg_renderer.py`.
  - Added `is_graph_transition_network()`, `render_graph_sheet_svg()`, and `include_graph_transitions: bool = False` on `render_project_svg()` so `ladder_all.svg` contains only pure LAD networks.
  - Updated `write_project_svgs()` to write separated outputs: `svg/network_XX.svg` + `svg/ladder_all.svg` (pure LAD), `svg/graph/graph_<slug>.svg` + `svg/graph/graph_all.svg` (GRAPH SFC), and `svg/graph_transitions/transition_XX.svg` (`TrCoil` rungs).
  - Filtered pure LAD networks in `html_dossier.py` Ladder tab, `Ladder (N)` badge, `Networks` KPI pill, and `default_tab` auto-selection; added bilingual Copy/Download buttons on SCL (`.scl`) and GRAPH SFC (`.svg`) cards.
  - Added local path inspector (`POST /api/inspect-path`), collapsible **Semantic Diff (2 Files)** panel, and separated `Ladder SVG` / `GRAPH SVG` (`/api/download/graph_all.svg`) / `SARIF` (`/api/download/lint.sarif`) downloads in `web_ui.py` and `scripts/build_pages.py`.

## [0.5.0] - 2026-12-23

### Added
- **Clean-Room TIA Portal GRAPH (SFC) Reconstructor (`graph.py`, `open-zap graph`):**
  - Extracts offline `PEData.plf` `<GraphStructure>` XML blobs (handling UTF-8 BOM + `\x00` padding), resolves step/transition names via `IdentXmlPart`, and links `<FlgNet RefId="...">` (`TrCoil`) transition conditions into readable boolean expressions.
  - Supports SimaticML `<ProgrammingLanguage>GRAPH</ProgrammingLanguage>` / `<Graph>` `.xml` exports including step `<Actions>`.
  - Emits JSON, Markdown (with Mermaid `flowchart TD`), and zero-CDN ISA-101 SVG SFC diagrams (`Init` double borders, `AltBegin`/`AltEnd`, `SimBegin`/`SimEnd`, and dashed `Jump` loop-backs), plus an embedded **GRAPH SFC / Secuencias GRAPH** tab in `html_dossier.py`.
- **PLCopen TC6 XML 2.01 `<SFC>` Export (`plcopen.py`):** Emits decoded `graph_blocks` as `<pou pouType="functionBlock">` with `<body><SFC>` (`<step>`, `<actionBlock>`, `<transition>`, `<selectionDivergence>`/`<selectionConvergence>`, `<simultaneousDivergence>`/`<simultaneousConvergence>`, and `<jumpStep>`).
- **GitHub Pages GRAPH SFC Demo (`scripts/build_pages.py`):** Added synthetic clean-room `demos/graph_sfc_demo.html` (`Packaging_Sequencer`, 5S / 6T, `AltBegin`/`AltEnd`, loop-back jump) with bilingual `EN | ES` button and `open_zap/graph.py` bundled in `open_zap.zip`.
- **Clean-Room `1440×900` SFC Screenshot:** Added `docs/assets/isa101_graph_sfc.png` embedded in bilingual `README.md` and `README.es.md`.

## [0.4.0] - 2026-12-23

### Added
- **Unified LAD + SCL Tag Cross-Reference (`xref.py`):** Comment- and string-safe SCL scanner (`//`, `(*...*)`, `/*...*/`, `'...'`), quoted identifier normalization (`"DB_Conv".Speed` → `DB_Conv.Speed`), Read/Write/Call-site tracking across assignments, `FOR` loops, expressions, and FB/FC `OutParam => target` bindings, plus `SCL:<block>:L<line>` formatting.
- **Static SCL Lint Rules (`OZ006`–`OZ008`):**
  - `OZ006` (`WARNING`, `SclCaseMissingElse`): `CASE ... OF` missing an `ELSE` branch.
  - `OZ007` (`WARNING`, `SclUnboundedLoop`): `WHILE TRUE DO` / `REPEAT ... UNTIL FALSE` without `EXIT` or `RETURN`.
  - `OZ008` (`INFO`, `SclEmptyControlBlock`): Empty `IF` / `ELSIF` / `ELSE` branch.
  - Full SARIF 2.1.0 rule registration (`OZ001`–`OZ008`) with accurate `startLine` and SCL jump links in the HTML dossier.
- **Native IEC SVG Symbols (`svg_renderer.py`):** Added inline `---|NOT|---` and terminal coil symbols `---(RT)---` (`ResetIECTimerCoil`), `---(JMP)---` (`Jump`), `---(JMPN)---` (`JumpN`), and `---(RET)---` (`Return`).

### Fixed
- **Exact Box Output-Pin Routing (`out_pin_y`):** Wired box outputs (such as `TONR.Q`) now route from the exact rendered `from_pin` y-coordinate instead of `ENO`, and unused synthetic `EN`/`ENO` rows are omitted on standard IEC timers/counters (`TON`, `TOF`, `TP`, `TONR`, `CTU`, `CTD`, `CTUD`).
- **ISA-101 HTML Dossier Inline SVG Scoping (`html_dossier.py`):** Scoped Light/Dark inline `<style>` rules (`.svg-light` / `.svg-dark`) so dark SVG stylesheets no longer override Light theme ladder cards.

## [0.3.0] - 2026-12-23

### Added
- **Offline Siemens SCL Extraction (`scl.py`):** Pure-stdlib `<SCLSource>` XML token-tree decoder extracting verbatim `.scl` blocks from `PEData.plf` into `project["scl_blocks"]`, `plcopen.xml` (`<ST>`), `diff`, and the HTML dossier.
- **SimaticML / TIA Openness / VCI `.xml` Input (`simaticml.py`):** Native ingestion of single `.xml` files and export directories for both LAD (`<FlgNet>`) and SCL (`<StructuredText>`).
- **Offline Tag Cross-Reference (`open-zap xref` / `--xref`):** Read/Write tracking across LAD networks and dead-coil (`write_only`) / external-input (`read_only`) classification.
- **ISA-101 Interactive HTML Dossier (`--html`) & Localhost Browser UI (`open-zap ui`):** Self-contained single-file HTML viewer (zero external URLs) with Light/Dark ISA-101 themes, click-a-tag cross-highlighting, and a `127.0.0.1` drag-and-drop web shell.
- **SARIF 2.1.0 Lint Output (`open-zap lint --format sarif`):** GitHub Code Scanning integration with deterministic `partialFingerprints`.
- **100% Client-Side GitHub Pages Web App (`scripts/build_pages.py`):** Static site generator and Pyodide WebAssembly inspector with instant LAD & SCL demos and 2-file semantic diffing.
- **Documentation & Disclaimers:** Upgraded bilingual `README.md` + `README.es.md` with screenshots, scope notes, and trademark/industrial-safety disclaimers.

## [0.2.0] - 2026-12-23

### Added
- **Semantic Project Diff (`open-zap diff`):** Network- and hardware-level comparison across MLFBs, Technology Objects, HMI screens, LAD negation flips, pin values, and FB instances.
- **Static PLC Ladder Linter (`open-zap lint` / `--lint`):** Rules `OZ001`–`OZ005` (`DuplicateCoilWrite`, `SetResetImbalance`, `UnguardedMotionCommand`, `DuplicateFbInstanceDb`, `UnresolvedSymbolicReference`).
- **Omron Sysmac Studio Migration Pack (`open-zap sysmac` / `--sysmac`):** Generates `sysmac_program.st`, `local_variables.csv`, `global_variables.csv`, `sysmac_ladder_guide.md`, and `migration_checklist.md`.

## [0.1.0] - 2026-12-23

### Added
- **Zero-Dependency Offline Extractor:** Reads Siemens TIA Portal `.zap*`, `.ap*`, `.zip`, unzipped project folders, and `PEData.plf` archives (LEB128 + zlib page chains) with `RID`/`UID`/`NID` symbol resolution.
- **PLCopen TC6 XML 2.01 Exporter (`--plcopen`):** IEC 61131-10 export preserving LAD wire topology and negation flags.
- **Standalone IEC SVG Ladder Renderer (`--svg`):** Light and Dark palettes (`network_XX.svg` and `ladder_all.svg`) with parallel `OR` branches, NC contacts/negated pins, and wired non-`EN` FB inputs.
- **Examples, Windows Helper & CI:** Curated `examples/1_servo` and `examples/3_servos`, read-only Windows TIA V18 Openness USB exporter, and GitHub Actions CI.

[0.4.0]: https://github.com/siegzeon0079/open-zap/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/siegzeon0079/open-zap/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/siegzeon0079/open-zap/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/siegzeon0079/open-zap/releases/tag/v0.1.0
