from __future__ import annotations

import datetime
import json
import os
import platform
import shutil
import sys
from collections.abc import MutableMapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from flask import Flask, abort, jsonify, make_response, render_template_string, request, send_from_directory
from sqlalchemy import Column, DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

try:
    import nbformat
    from nbconvert import HTMLExporter, MarkdownExporter, PythonExporter
except ImportError:  # Fallback für Umgebungen ohne nbformat/nbconvert
    nbformat = None  # type: ignore[assignment]
    HTMLExporter = None  # type: ignore[assignment]
    MarkdownExporter = None  # type: ignore[assignment]
    PythonExporter = None  # type: ignore[assignment]


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = os.environ.get("DOM2ORM_DB_PATH", str(BASE_DIR / "dom2orm_notebooks.db"))
EMU_LIB_PATH = Path(os.environ.get("EMU_CORE_SO", "/content/emu_lcc_cffi/libemu_core.so"))
ALLOWED_ORIGINS = {
    origin.strip()
    for origin in os.environ.get(
        "ALLOWED_ORIGINS",
        "https://v1rtu4lyz1um.com,https://m4tth4ck333.github.io",
    ).split(",")
    if origin.strip()
}
Base = declarative_base()


# --- 1. NotebookDom & Registry ---
class _FallbackCell:
    def __init__(self, cell_type: str, source: str, metadata: dict[str, Any] | None = None) -> None:
        self.cell_type = cell_type
        self.source = source
        self.metadata = metadata or {}


class _FallbackNotebook:
    def __init__(self, title: str = "notebook") -> None:
        self.title = title
        self.cells: list[_FallbackCell] = []
        self.metadata: dict[str, Any] = {}


class NotebookDom:
    """DOM-Hülle um ein Notebook mit JSONPath-Abfrage und Export-Hooks."""

    def __init__(self, dom_id: str, nb: Any = None, nb_path: Path | None = None) -> None:
        self.dom_id = dom_id
        self.nb_path = nb_path
        if nb is not None:
            self.nb = nb
        elif nbformat is not None and nb_path is not None and nb_path.exists():
            self.nb = nbformat.read(str(nb_path), as_version=4)
        elif nbformat is not None:
            self.nb = nbformat.v4.new_notebook()
        else:
            self.nb = _FallbackNotebook(title=dom_id)

        self.exporters: dict[str, Any] = {
            "json": lambda n: json.dumps(
                {
                    "dom_id": self.dom_id,
                    "cells": [
                        {
                            "index": i,
                            "cell_type": getattr(c, "cell_type", "code"),
                            "source": getattr(c, "source", ""),
                            "metadata": dict(getattr(c, "metadata", {}) or {}),
                        }
                        for i, c in enumerate(n.cells)
                    ],
                },
                indent=2,
                ensure_ascii=False,
            ),
            "md": lambda n: "\n\n".join(
                f"```python\n{getattr(c, 'source', '')}\n```"
                if getattr(c, "cell_type", "code") == "code"
                else str(getattr(c, "source", ""))
                for c in n.cells
            ),
            "html": lambda n: "<pre>"
            + "\n---\n".join(str(getattr(c, "source", "")) for c in n.cells)
            + "</pre>",
        }
        if nbformat is not None and HTMLExporter is not None:
            self.exporters["nbconvert_html"] = lambda n: HTMLExporter().from_notebook_node(n)[0]
        if nbformat is not None and MarkdownExporter is not None:
            self.exporters["nbconvert_md"] = lambda n: MarkdownExporter().from_notebook_node(n)[0]
        if nbformat is not None and PythonExporter is not None:
            self.exporters["nbconvert_py"] = lambda n: PythonExporter().from_notebook_node(n)[0]

    def add_code_cell(self, source: str, metadata: dict[str, Any] | None = None) -> int:
        if nbformat is not None:
            cell = nbformat.v4.new_code_cell(source=source, metadata=metadata or {})
        else:
            cell = _FallbackCell("code", source, metadata=metadata)
        self.nb.cells.append(cell)
        return len(self.nb.cells) - 1

    def add_markdown_cell(self, source: str, metadata: dict[str, Any] | None = None) -> int:
        if nbformat is not None:
            cell = nbformat.v4.new_markdown_cell(source=source, metadata=metadata or {})
        else:
            cell = _FallbackCell("markdown", source, metadata=metadata)
        self.nb.cells.append(cell)
        return len(self.nb.cells) - 1

    def update_cell(
        self,
        idx: int,
        source: str | None = None,
        cell_type: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if idx < 0 or idx >= len(self.nb.cells):
            raise IndexError(f"Zellindex {idx} liegt außerhalb des Bereichs.")
        cell = self.nb.cells[idx]
        if source is not None:
            cell.source = source
        if cell_type is not None:
            cell.cell_type = cell_type
        if metadata is not None:
            existing = dict(getattr(cell, "metadata", {}) or {})
            existing.update(metadata)
            cell.metadata = existing
        return {
            "index": idx,
            "cell_type": getattr(cell, "cell_type", "code"),
            "source": getattr(cell, "source", ""),
            "metadata": dict(getattr(cell, "metadata", {}) or {}),
        }

    def to_tree(self) -> dict[str, Any]:
        return {
            "id": self.dom_id,
            "tag": "notebook",
            "text": self.nb_path.name if self.nb_path else self.dom_id,
            "attrs": {"cells_count": len(self.nb.cells)},
            "children": [
                {
                    "id": f"{self.dom_id}_cell_{i}",
                    "tag": getattr(c, "cell_type", "code"),
                    "text": getattr(c, "source", ""),
                    "attrs": {"index": i, "metadata": dict(getattr(c, "metadata", {}) or {})},
                }
                for i, c in enumerate(self.nb.cells)
            ],
        }

    def query_jsonpath(self, path_expr: str = "$", default: Any = None) -> Any:
        payload = {
            "dom_id": self.dom_id,
            "cells": [
                {
                    "index": i,
                    "cell_type": getattr(c, "cell_type", "code"),
                    "source": getattr(c, "source", ""),
                    "metadata": dict(getattr(c, "metadata", {}) or {}),
                }
                for i, c in enumerate(self.nb.cells)
            ],
        }
        if path_expr == "$":
            return payload
        clean = path_expr[2:] if path_expr.startswith("$.") else path_expr[1:]
        curr: Any = payload
        for part in clean.split("."):
            if not part:
                continue
            if part == "*":
                if isinstance(curr, dict):
                    curr = list(curr.values())
                elif isinstance(curr, list):
                    curr = list(curr)
                else:
