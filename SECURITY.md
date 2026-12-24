# Security Policy

## Threat Model & Privacy Guarantee

`open-zap` is designed for **offline, read-only** inspection of Siemens TIA Portal archives and SimaticML `.xml` exports:

- **Zero network calls:** The CLI and Python library never contact external servers, send telemetry, or auto-update.
- **Zero writes to source archives:** Input `.zap*`, `.ap*`, `.zip`, `PEData.plf`, and `.xml` files are opened read-only.
- **100% client-side browser app:** The live GitHub Pages inspector executes inside Pyodide WebAssembly directly in your browser. Uploaded `.zap*`, `.zip`, and `.xml` files **never leave your device**.
- **Zero runtime dependencies:** Only the Python standard library is used at runtime, minimizing supply-chain exposure.
- **No PLC/HMI modification:** Even the optional Windows Openness helper (`tia_v18_inspect_export.ps1`) is read-only and never modifies or downloads to a PLC/HMI.

## Supported Versions

| Version | Supported |
| --- | --- |
| Latest `main` / current minor release | Yes |
| Older releases | Please upgrade to latest |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report vulnerabilities privately through **GitHub Security Advisories**:
1. Open the repository's **Security** tab on GitHub.
2. Click **Report a vulnerability** to open a private draft advisory.
3. Include a minimal synthetic reproduction (e.g., a small crafted SimaticML XML or archive structure description).

## Handling Confidential Plant Archives

Never attach real customer, OEM, or production plant `.zap*`, `.ap*`, `.plf`, or `.xml` backups to public issues, pull requests, or discussions. Always provide anonymized or synthetic snippets when reporting parsing issues.
