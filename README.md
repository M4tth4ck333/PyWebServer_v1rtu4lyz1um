# v1rtu4lyz1um.com — Open Emulator Based on Colab

**v1rtu4lyz1um.com** is an open emulator and experimental runtime workspace built around **Google Colab** (`CPython` and `PyPy3` / `ipypy3`), 
pairing a C-backed `EmulatorBase` (`cffi` with `lcc` and `cc`/`gcc` fallback) with `PyBoy`, `DOM2ORM` / `JSONPath` state inspection, `NotebookDom` synchronization,
and web/gateway bridges (`Flask`, `Socketify`, `Cheroot`, and ReactPy).

## Core Architecture

* **Colab Emulator Core (`EmulatorBase`, `cffi`, `lcc` / `cc`):** Compiles C emulation kernels (`lcc` when present in `PATH`, falling back to `cc`/`gcc`)
* into shared libraries (`.so`) loaded via `cffi.FFI().dlopen(...)` so execution works across both **CPython** and **PyPy3**.
* **Game Boy / Emulator Frontends (`PyBoy` & ReactPy):** Runs headless emulation sessions (`window="null"`), steps frames or sends button inputs,
*  and renders screen updates and controls through a ReactPy interface or web endpoints.
* **DOM2ORM & JSONPath State Layer:** Maps structured DOM/node trees into SQLite via SQLAlchemy (`Dom2OrmMapper`) and exposes JSONPath-style queries (`$`, `$.nodes.*`, `$.nodes.<id>`) and mutations.
* **NotebookDom & Gateway Sync:** Registers `NotebookDom` instances (`NotebookDomRegistry`, `attach_notebook_dom_to_gateway`), supports adding/updating
* code and markdown cells with re-sync into DOM2ORM, and provides local workspace file serving (`/files/`).
* **Hostinger, TLS & Base64 Helpers:** Configures `hostinger_api` from `HOSTINGER_API_TOKEN` with `verify_ssl=True`, redacts sensitive headers (`sanitize_headers`),
*  and encodes/decodes standard or URL-safe Base64 (`encode_b64`, `decode_b64`).

## Quick Start in Colab & Local Python

```bash
pip install cffi flask sqlalchemy reactpy pyboy pillow nbformat nbconvert
python dom2orm_jsonpath_notebook_flask.py

```

For the standalone Colab `EmulatorBase` (`lcc` + `cffi` + `CPython`/`PyPy3`) cells, run the `EmulatorBase` setup cell first and then
execute the `CPython` and `pypy3`/`ipypy3` check cell against `/content/emu_lcc_cffi/libemu_core.so`.

## Key Endpoints & Modules

| Target | Role |
| --- | --- |
| `v1rtu4lyz1um.com` | Project domain and open Colab-based emulator hub |
| `GET /files/` & `GET /files/<path>` | Directory listing and file serving scoped to the workspace folder |
| `GET, POST /api/notebooks` | List registered `NotebookDom` instances or append cells |
| `PATCH, PUT /api/notebooks/<dom_id>/cells/<idx>` | Update a cell by index and re-sync into DOM2ORM |
| `GET /api/dom2orm/<doc_id>` & `GET /api/jsonpath/<doc_id>` | Read persisted DOM2ORM documents and evaluate JSONPath expressions |

## Security & Operational Notes

* **Path Containment:** `/files/` resolves paths against the workspace root and rejects out-of-bounds paths with `403`.
* **Secrets & TLS:** Read `HOSTINGER_API_TOKEN` from environment variables only, keep `verify_ssl=True` by default,
*  and keep `Authorization`, `Cookie`, and token values redacted in logs and error outputs.


MIT License

Copyright (c) 2026 Jan Schroeder (v1rtu4lyz1um.com)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
