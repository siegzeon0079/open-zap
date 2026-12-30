# TODO

## Wave 1 — `open-zap` `v0.6.3` (`Z6.6.1 -> Z6.6.2 -> Z6.7.1 -> Z6.7.2`)
- [x] **Z6.6.1** — Read-only ST audit across local `Samples/` scanning `render_network_st()` output for `TODO`, `Ref#`, `Inst#`, unmapped math/compare/convert blocks (`NORM_X`, `SCALE_X`, `TONR`, `S_ODT`, `ADD`/`SUB`/`MUL`/`DIV`/`MOVE`), and FBD-to-ST edge cases.
- [x] **Z6.6.2** — Update `src/open_zap/sysmac_migration.py` to cleanly translate the top real-world blocks found in `Z6.6.1` + add unit tests in `tests/test_sysmac_migration.py` + update `CHANGELOG.md`.
- [x] **Z6.7.1** — Add a dossier toolbar segmented control (`Default | All LAD | All FBD | All ST`) in `src/open_zap/html_dossier.py` that switches all cards in the active tab (`tab-ladder` / `tab-fbd`) simultaneously while keeping per-card overrides working, plus bilingual EN/ES labels and tests in `tests/test_html_and_ui.py`.
- [x] **Z6.7.2** — Sync `README.md`, `README.es.md`, `docs/ARCHITECTURE.md`, and `CHANGELOG.md` (`Z6.6`, `Z6.7`), verify `pytest` and `build_pages.py`, and cut annotated tag `v0.6.3`.

## Wave 2 — TIA V13 SP1 Fidelity & Release Polish (`Z6.8.1 -> Z6.8.2`)
- [x] **Z6.8.1** — Resolve TIA V13 SP1 `PEData.plf` binary Ident records in `src/open_zap/extractor.py` so `<LRef>` and `<CRef CallType="GlobalCall">` calls resolve to canonical block/instance names instead of `Block#<ref_id>`, plus clean-room unit tests.
- [x] **Z6.8.1c** — Support standalone `RtData.plf` HMI runtime backups in `src/open_zap/extractor.py` (`_load_from_zipfile()`, `load_project_inputs()`, `process_loaded_project()`) and fix `<ORef/>` / dangling `<OCon>` `Ref#` accounting in `parse_flgnets()`.
- [x] **Z6.8.2** — Bilingual docs sync, release verification, and `v0.6.4` cut.

## Wave 3 — Structured WinCC HMI Metadata (`Z6.9.1 -> Z6.9.2 -> Z6.9.3`)
- [x] **Z6.9.1** — Read-only HMI deep recon across `Samples/` and `Samples/PLCs.backup/` confirming `PEData.plf` `ScreenView!`/`<Class>!`/`TextFieldText` framing and `RtData.plf` `GeneratorHmiTag`/UTF-16LE widget records.
- [x] **Z6.9.2** — Enrich `extract_hmi_inventory()` with custom/non-English screens, `widget_details`, `captions`, `hmi_tags`, and `popup_screens`, and render them in Markdown reports and the ISA-101 HTML dossier.
- [x] **Z6.9.3** — Bilingual docs sync and `v0.6.5` release cut.

## Wave 4 — HMI Geometry, Button Captions, Wireframe SVG & PLC Tag Links (`Z6.10.1 -> Z6.10.2 -> Z6.10.3`)
- [x] **Z6.10.1** — Read-only deep binary recon across `Samples/` and `Samples/PLCs.backup/` confirming `FormattedText01` button captions, pixel-exact `PEData.plf` / `RtData.plf` widget geometry, and variant-B `ScreenView!` screen names.
- [x] **Z6.10.2** — Extract `FormattedText01` button captions, variant-B `ScreenView!` screen names, pixel-exact `left`/`top`/`width`/`height` widget geometry, and HMI ↔ PLC `plc_tag_links` cross-reference, rendered in Markdown reports and the HTML dossier.
- [x] **Z6.10.3** — ISA-101 SVG screen wireframe preview in `html_dossier.py`, bilingual docs sync, and `v0.6.6` release cut.

## Wave 5 — Per-Screen HMI Layouts & Multi-Screen Wireframe Selector (`Z6.11.1 -> Z6.11.2 -> Z6.11.3`)
- [x] **Z6.11.1** — Read-only multi-screen widget ownership recon across `Samples/` and `Samples/PLCs.backup/` confirming `RtData.plf` `SCREEN`/`VIEW_*` relational tables and `PEData.plf` `05 10 cb 00` parent-screen handles.
- [x] **Z6.11.2** — Extract deterministic `screen_layouts` from `RtData.plf` and `PEData.plf`, add `render_hmi_screen_wireframes()`, and wire the multi-screen SVG selector bar into `html_dossier.py`.
- [x] **Z6.11.3** — Bilingual docs sync and `v0.6.7` release cut.

## Wave 6 — 1-to-1 HMI Captions & Multi-Page Runtime Text (`Z6.12.1 -> Z6.12.2 -> Z6.12.2b -> Z6.12.3`)
- [x] **Z6.12.1** — Verify `PEData.plf` widget OID caption handles and `RtData.plf` multi-page `\x05Start` text-store framing.
- [x] **Z6.12.2** — Join HMI captions 1-to-1 to widgets and render them on SVG wireframes, `<title>` tooltips, HTML dossiers, and Markdown `Caption` columns.
- [x] **Z6.12.2b** — Reassemble and parse exact multi-page `RtData.plf` `\x05Start` payload records.
- [x] **Z6.12.3** — Document the verified binary framing, synchronize bilingual docs, verify `0.6.8`, and cut the release.

## Wave 7 — TIA Portal DB Inventory & Start Values (`Z6.13.1 -> Z6.13.2 -> Z6.13.3`)
- [x] **Z6.13.1** — Inventory TIA Portal DB objects from `<AufDBBlock>`/`<DepDBBlock>` records in `<IdentXmlPart>`.
- [x] **Z6.13.2** — Decode `<Root>` interface `<Member>` declarations and `<Values><V p="..." v="..."/></Values>` start values (nested structs, array paths, `StdO`/`Offsets`, `Remanence`, `Accessibility`, and `RID` type mapping), and report them in HTML/Markdown with optional `db_values.csv`.
- [x] **Z6.13.3** — Document DB inventory/start-value decoding, synchronize bilingual docs, verify `97` tests, and cut `v0.6.9`.

## Wave 8 — OpenPLC/Beremiz PLCopen Parity & Wide-Monitor LAD Layout (`Z6.15`)
- [x] **Z6.15** — Emit `Config0`/`Res0`/`MainTask`/`pouInstance` and sanitized IEC identifiers/addresses in `plcopen.py` (defaulting `productVersion` to `__version__`), add `lad-svg` / `wide-svg` / `fbd-svg` classes and responsive CSS, update tests and bilingual docs, and cut `v0.6.10`.
- [x] **Z6.16** — Upgrade `open-zap` HTML dossier to canonical 2-column Block Explorer master-detail layout (`Ladder` & `SCL Blocks`) and lock `100vh` single-row Pages shell (`v0.6.11`).
- [x] **Z6.17** — Replace double dark-navy/teal SVG header with canonical `44px` ISA-101 header strip (`#E8EEF5` / `#2D3540` + `#2563EB` `LAD`/`FBD` pill), stretch Block Explorer sidebar (`align-items: stretch; min-height: 520px`), and tighten Row 2 utility bar for `1368×768` single-line layout (`v0.6.12`).
- [x] **Z6.18** — Add ISA-101 Compact sidebar layout (`Classic | Compact` toggle, `open_zap_layout` / `open-zap-layout` sync, `.compact-shell`), canonical segmented `EN | ES` toggle, `.privacy-pill` / `.demo-btn` / `.export-btn` parity, ISA-101.01 typography scale, `26px` KPI severity pills, ES `1368×768` zero-overflow labels, and dark SVG slate fill (`v0.6.13`).
- [x] **Z6.18b** — Update stale `#0b1120` dark-SVG assertions in `tests/test_offline_extractor.py` and `tests/test_svg_renderer.py` to `#252B33` and clip single-line `footer` with `max-width: 100%; overflow: hidden; text-overflow: ellipsis;` (`v0.6.14`).
- [x] **Z6.19** — Replace legacy teal FBD boxes with ISA-101 neutral slate, unify dark SVG header (`#252B33`) / body (`#2D3540`), fix dark `.explorer-item.active` contrast (`#E2E6EC`), and tighten `header.topbar` padding to `8px 18px` (`v0.6.15`).
- [x] **Z6.19b** — Add `.fn-title` to `.fn-def` SVG CSS rules so FBD box header titles render in `#E2E6EC` (Dark) / `#1E242B` (Light) (`v0.6.16`).
- [x] **Z6.19c** — Lock `.explorer-hdr` `letter-spacing: 0.05em` and `.explorer-item` `font-size: 13px` to match `open-awl` `v0.6.17` and `open-smc2` `v0.5.7` (`v0.6.17`).
- [x] **Z6.19d** — Remove horizontal `border-bottom` dividers between unselected `.explorer-item` rows in Block Explorer (`v0.6.18`).
- [x] **Z6.20** — Lock Block Explorer `font-family: inherit; font-weight: 400;`, remove `mono` from `.explorer-name`, add hover (`#F7F8FA` / `#333C48`), active + active-hover (`#1D4ED8` / `#E2E6EC`), and scoped ISA-101 neutral-slate `.explorer-item .badge` styles (`v0.6.19`).
- [x] **Z6.21** — Lock Classic Tab Bar (`nav.tabs` / `.tab-btn` / `.tab-btn.active`) and `.view-toggle-btn` to the canonical ISA-101.01 spec matching `open-awl` `v0.6.20` and `open-smc2` `v0.5.10` (`v0.6.20`).
- [x] **Z6.22** — Lock Text Code Visualizer (`pre.code-box` well, `Copy`/`Download` buttons, and single-pass stdlib `_highlight_scl_st()` with ISA-101.01 syntax palette) (`v0.6.21`).
- [x] **Z6.23** — Lock Viewer Pane Header Bar (`.nw-head` / `.code-toolbar` `44px`, `8px 14px`, `14px` `700` UI sans title, `11px` `600` metadata pill, `4px 9px` toggle, Dark `#2563EB` Download specificity fix) (`v0.6.22`).
- [x] **Z6.24** — ISA-101.01 Graphical Visualizer parity (`svg_renderer.py` `var(--svg-*)`, neutral-slate FB/FN, `MIN_LAD_WIDTH=960`, `<g class="svg-hdr">` inline crop, `Copy PNG`, SFC neutral-slate parity, `export.zip` in `build_pages.py`) (`v0.6.23`).
- [x] **Z6.25** — Crop inline SVG `height` attr alongside `viewBox` (`data-orig-viewbox`/`data-orig-height` restore in `copySvgAsPng`), align single-network LAD power rails (`left_rail_x = 24.0`, `right_rail_x = svg_w - 24.0`), and set `_RUNG_PAD_TOP = 18`, `_RUNG_PAD_BOT = 14` (`v0.6.24`).
- [x] **Z6.26** — Standardize `Copy PNG` (`12px`/`600`/`line-height: 1.2`/`5px 10px`) and `graph.py` SFC font scale (`11.5px` `600`/`700`, `10.5px` `500`) (`v0.6.25`).
- [x] **Z6.27** — IEC 61131-3 strictness: uppercase `EN`/`ENO`, sharp `rx="0"` FB/FN/FBD boxes and SFC steps, downward links without arrowheads, solid upward loop-back arrows, and attached Table 42 `[ Qualifier | Action ]` SFC blocks (`v0.6.26`).
- [x] **Milestone `v0.7.0`** — Aligned with `open-awl` and `open-smc2` at `v0.7.0` (ISA-101.01 + IEC 61131-3 parity milestone; strict SemVer 2.0.0 adopted).
- [x] **Milestone `v0.8.0`** — Standardized Data Tables to ISA-101.01 Section 3e (`var(--bg-surface)` `<th>`, `11px`/`700`/UPPERCASE, `7px 10px` cells, `#1D4ED8`/`#93C5FD` table links, flush cards, `8px 12px` toolbar); synced `docs/design_guidelines.md`.
- [x] **Patch `v0.8.1`** — Fixed Dark-mode inline table badge contrast and aligned `PLCopen XML` / `Sysmac Migration` headers (`#2563EB` active switcher & `Download` buttons); synced `docs/design_guidelines.md`.
- [x] **Milestone `v0.9.0`** — Refactored **Hardware & TOs** (`#tab-hw`) to canonical Section 3g single flush card with stacked tables, MLFB auto-classification badges, filter toolbar, `hardware.csv` export, and unit tests; synced `docs/design_guidelines.md`.
- [x] **Patch `v0.9.1`** — Pre-1.0 stabilization pass: 0 ruff errors, `-V`/`--version` CLI parity + test, `requires-python = ">=3.11"`, `Development Status :: 4 - Beta`, refreshed `README.md`.
- [x] **Patch `v0.9.2`** — Fixed `extract_hardware_mlfbs()` wildcard mask filtering (`"xx"`/`"*"`) and canonical spacing/hyphen deduplication with unit tests.
- [x] **Milestone `v0.10.0`** — Replaced Pages demo/export button strips with unified ISA-101 `#demo-select` & `#export-select` dropdowns (`.shell-select`) and synced `docs/design_guidelines.md`.
- [x] **Milestone `v0.11.0`** — Expanded built-in instant demo library from 3 to 5 clean-room MIT synthetic demos (`Packaging Cell (HMI + HW)` and `Process PID (SCL + FB)`) with full EN/ES labels and test coverage.
- [x] **Z5.1** — Capture `<GraphStructure>` root attributes (`Version`, `AddInfoNetId`), parse companion `<AddInfos>` XML (`parse_graph_add_infos_xml()`), preserve `IdentXmlPart` `ident_source` hint on `GraphSequence`, document the verified schema in `docs/ZAP_FORMAT.md`, and add synthetic unit tests in `tests/test_graph.py`.
- [x] **Z5.2** — Add metadata-only `extract_cpu_devices()` (`devices[]` inventory) in `extractor.py` (defaulting to `[]` in `simaticml.py`), render **Detected CPU Stations** in `#tab-hw` (`html_dossier.py`), document multi-CPU `PEData.plf` findings in `docs/ZAP_FORMAT.md`, and add synthetic unit tests in `tests/test_hardware_3g.py`.
- [x] **Z9.1** — Security hardening: add `validate_zip_member_path()`, `parse_xml_safe()`, and `sanitize_csv_cell()` in `src/open_zap/limits.py`, wire `parse_xml_safe()` into `src/open_zap/scl.py`, apply `sanitize_csv_cell()` across all CSV writers in `src/open_zap/sysmac_migration.py`, verify two-job `.github/workflows/pages.yml` and `rel="noopener noreferrer"` in `scripts/build_pages.py`, and add `tests/test_security_hardening.py`.
