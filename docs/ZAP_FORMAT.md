# TIA Portal (`.zap*` / `.ap*` / SimaticML / `PEData.plf`) Format Reference (`open-zap`)

> **Clean-room notice:** Every magic byte, XML element, decompression bound, and container rule in this document is derived strictly from `src/open_zap/` (`extractor.py`, `limits.py`, `simaticml.py`, `scl.py`, `graph.py`, `hmi_svg.py`). `open-zap` is a read-only, pure-stdlib Python `>=3.11` offline inspector.

---

## 1. Supported Containers & Detection (`src/open_zap/extractor.py`, `simaticml.py`)

`open-zap` accepts four input shapes:

1. **`.zap*` archives** (`.zap15`, `.zap16`, `.zap17`, `.zap18`, `.zap19`, …) — ZIP containers holding a TIA Portal project directory with `System/PEData.plf`, optional `.ap*` project XML, and optional `RtData.plf`.
2. **`.zip` bundle archives** — containing a TIA Portal project folder or nested `.zap*`/`.zip` archives (recursively unpacked up to `MAX_ZIP_DEPTH`).
3. **Unzipped TIA Portal project folders** — containing `System/PEData.plf` (and `.ap*` / `RtData.plf`).
4. **Direct `PEData.plf` paths** or **SimaticML / TIA Openness / VCI `.xml` files** (`is_simaticml_xml()` / `load_simaticml_project()` in `simaticml.py`).

Inside `_load_from_zipfile()`, project members are matched by:
- `n.endswith("PEData.plf")` → primary PLC database (`plf`)
- `re.search(r"\.ap\d+(?:_\d+)?$", n, re.IGNORECASE)` → project header XML (`ap_xml`)
- `n.endswith("RtData.plf")` → optional runtime/HMI archive (`rt_plf`)
- Nested archives matching `r"\.(?:zap\d+(?:_\d+)?|zip)$"` (case-insensitive, non-directory)

---

## 2. Decompression & Archive Safety Bounds (`src/open_zap/limits.py`)

All archive and stream extraction paths enforce pure-stdlib upper bounds:

| Symbol | Value / Behavior |
| :--- | :--- |
| `MAX_DECOMPRESSED_BYTES` | `128 * 1024 * 1024` (128 MiB per ZIP member or zlib stream) |
| `MAX_ZIP_TOTAL_BYTES` | `256 * 1024 * 1024` (256 MiB cumulative uncompressed bytes per archive) |
| `MAX_ZIP_MEMBERS` | `10_000` (non-directory members) |
| `MAX_ZIP_DEPTH` | `3` (maximum nested ZIP recursion depth checked in `_load_from_zipfile()`) |
| `check_zip_limits(zf, ...)` | Validates non-directory member count against `max_members` and sum of declared `info.file_size` against `max_total_bytes`. |
| `read_zip_member_bounded(zf, member_or_info, *, max_bytes=MAX_DECOMPRESSED_BYTES)` | Reads `max_bytes + 1` bytes from `zf.open(...)`; raises `ValueError` on overflow. `_load_from_zipfile()` also tracks cumulative `total_read` against `MAX_ZIP_TOTAL_BYTES`. |
| `decompress_zlib_bounded(data, *, max_bytes=MAX_DECOMPRESSED_BYTES)` | Uses `zlib.decompressobj().decompress(data, max_length=max_bytes + 1)`; raises `ValueError` if `len(out) > max_bytes` or `decomp.unconsumed_tail` is non-empty. |

---

## 3. `PEData.plf` Zlib Page Reconstruction (`reconstruct_plf_blobs`)

`extractor.py` recovers logical blobs from `PEData.plf` without relying on undocumented outer database indexes:

1. Scans for `0x78 0x5E` zlib stream headers across `PEData.plf`.
2. Decompresses each candidate window (`min(plf_len, idx + 300_000)`) via `decompress_zlib_bounded()` and verifies `decomp.eof` and `len(dec) > 0`.
3. Computes `comp_len = len(window) - len(decomp.unused_data)`.
4. Calls `read_varint_backwards_match(plf, idx, comp_len)` to check whether 1–4 preceding bytes decode as an LEB128 varint matching `comp_len`.
5. Chains contiguous back-to-back chunks (`cur = nxt`) into logical multi-page blobs.

---

## 4. `<FlgNet>`, `<SCLSource>` & SimaticML Extraction

### `<FlgNet>` Ladder/FBD Networks (`extractor.py`, `simaticml.py`)
- Both `PEData.plf`-recovered `<FlgNet>` XML payloads and standalone SimaticML XML exports (`_parse_simaticml_flgnet()`) are normalized into the same network dict schema (`index`, `nid`, `elements`, `wires`, `operand_details`).
- Preserves `<Wire>` topology (`pcon_links` mapping source/destination element `uid` and pin names), `Part`/`Call` elements, FB `instance` names, and resolved symbolic operands (with unresolved placeholders tagged as `Ref#...` / `Inst#...`).

### `<SCLSource>` XML Token Reconstruction (`src/open_zap/scl.py`)
- `decode_scl_source(xml_str)` walks Siemens `<SCLSource>` XML token trees to reconstruct readable Structured Text source code, preserving comments, line breaks, and block metadata (`_infer_scl_name()` when no explicit name is attached).
- `simaticml._parse_simaticml_scl()` performs equivalent extraction for SimaticML `<StructuredText>` networks.

### XML Escape Decoding
- `decode_xml_escapes()` converts Siemens `_xHHHH_` hex escapes (4-digit Unicode code points) back to characters.

### `<GraphStructure>` & Companion `<AddInfos>` Metadata (`src/open_zap/graph.py`)
- Offline `PEData.plf` `<GraphStructure>` blobs carry root attributes `Version` (observed `"11.0.0.0"`) and `AddInfoNetId` (observed constant slot `"7"`). `AddInfoNetId` does not directly match `<FlgNet RefId="...">` or `<FlgNet ID="...">`; instead it references the companion `<AddInfos>` metadata slot.
- Companion `<AddInfos Version="...">` blobs (typically within ±3 blobs of `<GraphStructure>`) carry:
  - `<ExternalJumps />` and `<AdditionalTexts />`
  - `<ExtensionBlock RefId="..." UId="..." />`
  - `<Alarming><CategoryProperties><Category Index="..."><EnablerOperand RefId="..." UId="..." /><DisplayClass>...</DisplayClass></Category></CategoryProperties>` plus `Interlock`/`Supervision`/`Warning` category and subcategory elements (`InterlockCategory`, `InterlockSubcategory1/2`, `SupervisionCategory`, `SupervisionSubcategory1/2`, `WarningCategory`, `WarningSubcategory1/2`).
- `IdentXmlPart` ownership matching (`_pick_ident_source_for_sequence()`) links `<GraphStructure>` step/transition `(UId, RefId)` pairs to their source `IdentXmlPart` entry and preserves that hint on `GraphSequence.ident_source`.

### Multi-CPU Station Inventory (`devices[]`, `src/open_zap/extractor.py`)
- TIA Portal multi-CPU projects store all stations inside a single `PEData.plf` (no separate per-CPU `.plf` files).
- `PLC_\d+` station names appear in binary records (not XML blobs) near `6ES7 21*` (S7-1200) and `6ES7 51*` (S7-1500) CPU MLFBs.
- `extract_cpu_devices()` performs a metadata-only scan pairing `PLC_\d+` tokens with `6ES7 [25]1*` MLFBs within a bounded byte window (`±512` bytes, ASCII/UTF-8 and UTF-16LE), returning deduplicated `{"name", "mlfb", "family"}` entries in `project["devices"]`.
- `open-zap` intentionally keeps block/network/DB lists flat rather than guessing binary object-graph block ownership.

---

## 5. Decoded vs. Undecoded Scope

| Area | Status | Notes |
| :--- | :--- | :--- |
| `.zap*` / `.zip` / `.ap*` container loading | Decoded | Bounded by `limits.py` (`MAX_ZIP_DEPTH = 3`, `MAX_ZIP_TOTAL_BYTES = 256 MiB`, `MAX_ZIP_MEMBERS = 10,000`). |
| `PEData.plf` `<FlgNet>` (LAD/FBD) | Decoded | Reconstructed from LEB128-prefixed `0x78 0x5E` zlib pages with full `<Wire>` topology. |
| `PEData.plf` `<SCLSource>` | Decoded | Reconstructed from XML token trees (`scl.py`). |
| SimaticML / Openness / VCI `.xml` | Decoded | Standalone `<FlgNet>` and `<StructuredText>` blocks (`simaticml.py`). |
| TIA Portal GRAPH (SFC) | Partial / Best-effort | `graph.py` parses recoverable GRAPH structures into SFC SVG/Markdown; compressed or proprietary binary S7-GRAPH blobs without recoverable XML/metadata are not decoded. |
| `RtData.plf` HMI internals | **Metadata / wireframe only** | `RtData.plf` is loaded when present; `hmi_svg.py` renders ISA-101 wireframes from extracted HMI widget metadata, while proprietary binary `RtData.plf` screen/script internals remain undecoded. |
| Vendor-encrypted / password-protected blocks | **Not decoded** | `open-zap` never embeds decryption keys or bypasses vendor protection. |
