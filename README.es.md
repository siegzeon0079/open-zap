# open-zap

> **Desarrollo temprano (0.x):** Este proyecto está en una etapa temprana de desarrollo; las interfaces y el comportamiento pueden cambiar entre versiones.

[English](README.md) | **Español** · [Historial de cambios](CHANGELOG.md)

[![CI](https://github.com/siegzeon0079/open-zap/actions/workflows/ci.yml/badge.svg)](https://github.com/siegzeon0079/open-zap/actions/workflows/ci.yml)
[![Pages](https://github.com/siegzeon0079/open-zap/actions/workflows/pages.yml/badge.svg)](https://github.com/siegzeon0079/open-zap/actions/workflows/pages.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python >=3.10](https://img.shields.io/badge/Python-%3E%3D3.10-blue.svg)](pyproject.toml)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero-2563EB.svg)](pyproject.toml)
[![Live Web App](https://img.shields.io/badge/Live%20Web%20App-Pyodide%20WASM-2563EB.svg)](https://siegzeon0079.github.io/open-zap/)

Inspector offline de proyectos Siemens TIA Portal y SimaticML sin dependencias externas: extractor LAD/SCL/FBD/GRAPH SFC, exportador PLCopen TC6 XML 2.01, renderizador SVG IEC de diagramas escalera, linter estático PLC (`OZ001`–`OZ008` + SARIF 2.1.0), referencias cruzadas de etiquetas (`xref`), comparación semántica (`diff`), generador de migración a Omron Sysmac Studio e informe interactivo HTML ISA-101.

> **Demo en el Navegador (Sin Subir Archivos):** Prueba **`open-zap`** al instante en **[https://siegzeon0079.github.io/open-zap/](https://siegzeon0079.github.io/open-zap/)** — incluye demos precompilados LAD, SCL y GRAPH SFC además de un inspector 100% local en WebAssembly (Pyodide). Tus archivos `.zap*`, `.zip` y `.xml` **nunca salen de tu equipo**.

---

## Capturas de Pantalla y Vista Previa

| Dossier ISA-101 LAD (`servo_station.html`) | Dossier Mixto LAD + SCL (`conveyor_scl_lad.html`) |
| --- | --- |
| ![Dossier ISA-101 LAD](docs/assets/isa101_web_ui.png) | ![Dossier ISA-101 Mixto LAD y SCL](docs/assets/isa101_scl_dossier.png) |

**Dossier ISA-101 TIA Portal GRAPH SFC (`graph_sfc_demo.html`):**

![Dossier ISA-101 GRAPH SFC](docs/assets/isa101_graph_sfc.png)

**Renderizado SVG IEC Independiente (`examples/3_servos/ladder_all.svg`):**

![Ejemplo SVG de Diagrama Escalera 3 Servos](examples/3_servos/ladder_all.svg)

---

## Formatos Soportados y Alcance

- **Entradas:**
  - Archivos de proyecto TIA Portal `.zap15`–`.zap21`
  - Archivos `.zip` y paquetes anidados `.zip`-con-`.zap*`
  - Carpetas descomprimidas de proyectos TIA Portal (que contengan `*.ap*` y `System/PEData.plf`)
  - Archivos directos `System/PEData.plf` y respaldos independientes de runtime HMI (`RtData.plf` / `RtData.idx` sin `PEData.plf`)
  - Archivos y carpetas **SimaticML / TIA Openness / VCI `.xml`** (tanto LAD `<FlgNet>` como SCL `<StructuredText>`)
- **Alcance:**
  - Estrictamente **Siemens TIA Portal** (lógica LAD `<FlgNet>`, FBD `<FlgNet Lang="FBD_CLASSIC">`, SCL `<SCLSource>` y GRAPH SFC: verificada offline en **V13 SP1–V21**; referencias de hardware MLFB: **V10.5–V21**).
  - TIA STL, Safety (`F_LAD` / `F_FBD`), Cause & Effect Matrix (`CEM`) y los archivos heredados S7-200 STEP 7-Micro/WIN `.mwp` están **fuera de alcance** (planificados solo si se añaden fixtures de muestra verificados).

---

## Características

- **Extracción 100% Offline de LAD (`<FlgNet>`) y SCL (`<SCLSource>`):** Reconstruye redes LAD preservando la topología completa `<Wire>` y la resolución de operandos `(RID, UID, NID)` — incluyendo **resolución binaria de Ident en `PEData.plf` de TIA V13 SP1** para llamadas `<LRef>`/`<CRef>` y conteo preciso de `OpenCon` vs. `<OCon>` sin resolver (`Ref#`) — además de bloques SCL textuales (`scl/block_XX.scl`) con comentarios, sangría, operadores, palabras clave, símbolos y llamadas.
- **Ingesta SimaticML / VCI XML:** Carga archivos `.xml` individuales o carpetas completas exportadas desde TIA Openness / VCI con el mismo flujo de trabajo.
- **Renderizador SVG IEC Nativo de Escalera, FBD y GRAPH (`--svg`):** Paletas clara y oscura con salidas separadas: escalera pura (`svg/network_XX.svg` + `svg/ladder_all.svg`), FBD IEC 61131-3 nativo (`svg/fbd/fbd_XX.svg`), GRAPH SFC (`svg/graph/graph_<slug>.svg` + `svg/graph/graph_all.svg`) con metadatos raíz `<GraphStructure>` (`Version`, `AddInfoNetId`), análisis XML complementario `<AddInfos>` y sugerencias de origen `IdentXmlPart`, y escalones de transición `TrCoil` `---( # )---` (`svg/graph_transitions/transition_XX.svg`).
- **Exportación PLCopen TC6 XML 2.01 (`--plcopen`):** Salida IEC 61131-10 (`plcopen.xml`) que incluye POUs `<LD>` (LAD), `<FBD>` (FBD), `<ST>` (SCL) y `<SFC>` (GRAPH).
- **Referencias Cruzadas de Etiquetas (`xref` / `--xref`):** Rastreo unificado de Lecturas/Escrituras entre redes LAD (contactos, bobinas, `Move`, `SEL`, pines FB/FC) y bloques SCL (asignaciones, bucles `FOR`, llamadas FB/FC, expresiones); clasifica `internal`, `write_only` (salidas / bobinas sin lectura) y `read_only` (entradas / HMI / DB).
- **Comparación Semántica (`open-zap diff`):** Compara MLFBs de hardware, Technology Objects, pantallas HMI, redes LAD (cambios de negación, pines, instancias) y bloques SCL (diff unificado).
- **Linter Estático PLC (`open-zap lint` / `--lint`):** Detecta reglas `OZ001`–`OZ008` en LAD y SCL con salida en texto, JSON y **SARIF 2.1.0** para GitHub Code Scanning.
- **Paquete de Migración Omron Sysmac Studio (`open-zap sysmac` / `--sysmac`):** Genera `sysmac_program.st`, `local_variables.csv`, `global_variables.csv`, `sysmac_ladder_guide.md` y `migration_checklist.md` — incluyendo traducción nativa a ST IEC para operaciones matemáticas LAD/FBD (`Add`/`Sub`/`Mul`/`Div`/`Mod`), bloques de flanco `PBox`/`NBox`, `Convert`, `LIMIT`, `ResetIECTimerCoil`, `Not` en línea y bloques temporizador/contador/`Call` en FBD.
- **Inventario DB y Valores de Arranque TIA Portal:** Inventaría bloques DB offline mediante registros `<AufDBBlock>`/`<DepDBBlock>` en `<IdentXmlPart>` y decodifica declaraciones `<Member>` de la interfaz `<Root>` con valores de arranque `<Values><V p="..." v="..."/></Values>`, incluidos structs anidados, rutas de arrays, `StdO`/`Offsets`, `Remanence`, `Accessibility` y mapeo de tipos `RID`. Las instantáneas/valores actuales en línea no se almacenan offline en `PEData.plf`. El dossier HTML y el informe Markdown incluyen secciones **Bloques de Datos y Valores de Arranque**; los paquetes Sysmac pueden incluir `db_values.csv`.
- **Dossier HTML Interactivo ISA-101 (`--html`) e Interfaz Local (`open-zap ui`):** Visor HTML autónomo de un solo archivo (sin URLs externas) con selector global **`Default | All LAD | All FBD | All ST`** en la barra superior además de pestañas de Escalera pura y FBD que incluyen selector **`LAD | FBD | ST`** por red (Copiar/Descargar dinámico para `_lad.svg`, `_fbd.svg` y `.st`), Bloques SCL (Copiar/Descargar `.scl`), GRAPH SFC (Copiar/Descargar `.svg`), Referencias Cruzadas, Lint, Hardware y TOs, Migración Sysmac y PLCopen XML, además de un servidor local `127.0.0.1` con arrastrar y soltar, inspector de rutas locales, Diff Semántico (2 archivos) y descargas `HTML` / `PLCopen XML` / `Ladder SVG` / `GRAPH SVG` / `SARIF` / `Sysmac ZIP`.
- **Inventario de Hardware, Technology Objects y HMI:** Extrae números de pedido MLFB, inventario de estaciones multi-CPU `devices[]` basado en metadatos (mostrado en la tabla **Estaciones CPU Detectadas** en la pestaña Hardware), tipos/instancias TO (`PositioningAxis`, `PID_Compact`, etc.), direcciones de tablas de observación y datos WinCC HMI estructurados — pantallas `ScreenView!` personalizadas/no inglesas (incluyendo variante B en `after[32:]`), conteo de pantallas emergentes, clases de widgets tipados (`Button`, `TextField`, `IOField`, etc.) con geometría exacta en píxeles (`PEData.plf` + `RtData.plf`), distribuciones deterministas por pantalla `screen_layouts` (tablas relacionales compiladas `SCREEN`/`VIEW_*` en `RtData.plf` con dimensiones exactas de panel y manejadores padre `05 10 cb 00` en `PEData.plf`), leyendas de widgets `TextFieldText` / `FormattedText01` asociadas 1-a-1 a OID de widgets `PEData.plf`, flujos de texto multipágina `\x05Start` de `RtData.plf`, etiquetas `GeneratorHmiTag` desde `RtData.plf`, referencia cruzada HMI ↔ PLC (`plc_tag_links`) y una **vista previa interactiva multipantalla wireframe SVG ISA-101** (`render_hmi_screen_wireframes()`) con leyendas en widgets y tooltips `<title>` en el dossier HTML. Las salidas Markdown y HTML incluyen el texto correspondiente de la columna `Caption`.

---

## Inicio Rápido e Instalación

Requiere **Python 3.10+** (solo biblioteca estándar — cero dependencias externas en tiempo de ejecución). Funciona en Windows, Linux y macOS.

```bash
# Instalación editable (habilita el comando `open-zap`)
pip install -e .

# O ejecutar directamente sin instalar
python -m open_zap --help
```

### Comandos CLI Comunes

```bash
# Extracción offline completa con PLCopen XML, SVG, dossier HTML, XRef, Lint y paquete Sysmac
open-zap project.zap18 --out ./offline_exports --plcopen --svg --html --xref --lint --sysmac

# Archivo o carpeta XML SimaticML / TIA Openness / VCI
open-zap ./openness_export_dir --out ./offline_exports --svg --html --xref

# Reconstrucción TIA Portal GRAPH (SFC) (Markdown, JSON o SVG ISA-101)
open-zap graph project.zap18 --format svg -o sequence.svg

# Referencias cruzadas de etiquetas (Markdown, filtrado o JSON)
open-zap xref project.zap18 --symbol Axis --output xref.md
open-zap xref project.zap18 --json

# Comparación semántica entre dos revisiones (código de salida 1 si hay cambios)
open-zap diff v1.zap18 v2.zap18 --output diff.md --exit-code

# Linter estático PLC (texto, JSON o SARIF 2.1.0)
open-zap lint project.zap18 --strict
open-zap lint project.zap18 --format sarif -o open-zap.sarif

# Paquete de migración Sysmac Studio (Omron NJ/NX)
open-zap sysmac project.zap18 --output ./sysmac_migration

# Interfaz web local ISA-101 con arrastrar y soltar
open-zap ui project.zap18 --port 8765
```

### Reglas del Linter Estático PLC (`OZ001`–`OZ008`)

| Regla | Severidad | Descripción |
| --- | --- | --- |
| `OZ001` | `ERROR` | Bobina estándar duplicada (`Coil`) escribiendo en la misma etiqueta en 2 o más ubicaciones (se permiten pares `SCoil`/`RCoil`). |
| `OZ002` | `WARNING` | Desbalance Set/Reset (`SCoil` sin `RCoil`, o `RCoil` sin `SCoil` para una etiqueta). |
| `OZ003` | `WARNING` | Comando de movimiento sin protección (`MC_MOVE*`, `MC_HOME`) con entrada `Execute` faltante o constante `TRUE`/`1`. |
| `OZ004` | `WARNING` | DB de instancia FB duplicado reutilizado en 2 o más llamadas FB. |
| `OZ005` | `INFO` | Referencia simbólica sin resolver (`Ref#...`) en algún contacto, bobina o pin. |
| `OZ006` | `WARNING` | Sentencia SCL `CASE ... OF` sin rama `ELSE`. |
| `OZ007` | `WARNING` | Bucle SCL no acotado (`WHILE TRUE DO` / `REPEAT ... UNTIL FALSE`) sin `EXIT` ni `RETURN`. |
| `OZ008` | `INFO` | Rama SCL `IF` / `ELSIF` / `ELSE` vacía con solo espacios o comentarios. |

### GitHub Actions Code Scanning (SARIF 2.1.0)

```yaml
- name: Run open-zap PLC linter
  run: open-zap lint path/to/project.zap18 --format sarif -o open-zap.sarif
  continue-on-error: true

- name: Upload SARIF to GitHub Code Scanning
  uses: github/codeql-action/upload-sarif@v3
  with:
    sarif_file: open-zap.sarif
```

---

## Ejemplos Seleccionados

- [`examples/1_servo/`](examples/1_servo/) — [`ladder_all.svg`](examples/1_servo/ladder_all.svg), [`plcopen.xml`](examples/1_servo/plcopen.xml), [`report.md`](examples/1_servo/report.md)
- [`examples/3_servos/`](examples/3_servos/) — [`ladder_all.svg`](examples/3_servos/ladder_all.svg), [`plcopen.xml`](examples/3_servos/plcopen.xml), [`report.md`](examples/3_servos/report.md)

---

## Exportador USB Opcional con TIA Portal V18 Openness (Windows)

Para exportaciones SimaticML XML completas directamente desde una instalación de TIA Portal V18 (solo lectura; nunca modifica ni descarga a un PLC o HMI), este repositorio también incluye [`tia_v18_inspect_export.ps1`](tia_v18_inspect_export.ps1) y [`run_tia_export.bat`](run_tia_export.bat).

- Requiere Windows PowerShell 5.1, TIA Portal V18 + Openness V18 y pertenecer al grupo de Windows `Siemens TIA Openness`.
- Copia archivos `.zap18` o carpetas `<carpeta>\*.ap18` junto a `run_tia_export.bat` y haz doble clic.

---

## Avisos Legales y Exenciones de Responsabilidad

### Marcas Registradas y No Afiliación

`open-zap` es un proyecto independiente de código abierto desarrollado en sala limpia (*clean-room*) y **no está afiliado, respaldado ni patrocinado por Siemens AG ni por OMRON Corporation**.

Siemens, SIMATIC, STEP 7, TIA Portal y SINAMICS son marcas registradas de Siemens AG. OMRON y Sysmac Studio son marcas registradas de OMRON Corporation. PLCopen es una marca registrada de PLCopen.

### Exención de Responsabilidad de Ingeniería y Seguridad Industrial

`open-zap` es una herramienta de solo lectura para inspección offline, documentación, análisis estático y asistencia a la migración, proporcionada **"tal cual"** bajo la [Licencia MIT](LICENSE). Cualquier exportación de PLCopen XML, guías de migración ST/CSV/escalera para Omron Sysmac Studio o resultados de lint/referencias cruzadas **deben ser revisados exhaustivamente, compilados, simulados y validados en materia de seguridad por un ingeniero de control calificado** antes de descargarlos o ponerlos en marcha en maquinaria industrial real.

### Privacidad y Desarrollo Limpio

`open-zap` no contiene telemetría, no tiene dependencias externas de Python en tiempo de ejecución ni incluye binarios o DLLs de fabricantes. Al usar la aplicación web de GitHub Pages, todo el análisis se ejecuta 100% de forma local en tu navegador mediante WebAssembly (Pyodide). Tanto la shell de Pages como los dossiers HTML independientes incluyen un pie de página bilingüe EN/ES de exención de marcas Siemens/OMRON/PLCopen (deduplicado automáticamente dentro del iframe de Pages).

---

## Documentación y Contribuciones

- Pruebas paralelas de corpus local: `python scripts/test_samples.py` (con `-j`/`--workers`; `Samples/` es solo local y está en `.gitignore`).

- **Versión preparada:** `v0.12.2` (SemVer 2.0.0 estricto, solo biblioteca estándar de Python 3.11+).
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — arquitectura del pipeline, recuperación `PEData.plf` / `<FlgNet>`, enlace GRAPH SFC + `TrCoil`, separación SVG y despliegue Pyodide WASM.
- [docs/ZAP_FORMAT.md](docs/ZAP_FORMAT.md) — referencia *clean-room* de contenedores `.zap*`/`.ap*`/SimaticML/`PEData.plf`/`RtData.plf`, `limits.py`, `<FlgNet>` y `<SCLSource>`.
- [docs/ZAP_PROGRAMMING_GUIDE.md](docs/ZAP_PROGRAMMING_GUIDE.md) — renderizado `LAD`/`FBD`/`SCL`, `PLCopen TC6 XML 2.01`, `xref`, lint `OZ001`–`OZ008` (SARIF 2.1.0) y migración Sysmac.
- [CONTRIBUTING.md](CONTRIBUTING.md) — configuración local, verificación, compatibilidad Python 3.11 y reglas *clean-room*.
- [SECURITY.md](SECURITY.md) — modelo de seguridad offline y reporte privado de vulnerabilidades.

## Ecosistema Hermano

| Repositorio | Plataforma Destino | Formatos |
| :--- | :--- | :--- |
| **[open-smc2](https://github.com/siegzeon0079/open-smc2)** | Omron Sysmac Studio | `.smc2` |
| **[open-awl](https://github.com/siegzeon0079/open-awl)** | Siemens STEP 7 (Classic) | `.s7p`, `.zip` |
| **[open-zap](https://github.com/siegzeon0079/open-zap)** | **Siemens TIA Portal** | **`.zap*`, `.ap*`** |
| **[open-ab](https://github.com/siegzeon0079/open-ab)** | Rockwell / Allen-Bradley (Studio 5000, RSLogix 500, CCW, PanelView, PowerFlex) | `.ACD`, `.L5X`, `.L5K`, `.RSS`, `.ccwarc`, `.apa`, `.csf`, `.iuux` |
| **[open-loguito](https://github.com/siegzeon0079/open-loguito)** | Siemens LOGO!Soft Comfort | `.lsc`, `.lld`, `.lma`, `.lnp`, `.mnp`, `.zip` |
