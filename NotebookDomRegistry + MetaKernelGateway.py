from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class NotebookDomRegistry:
    """Verwaltet polymorphe NotebookDom-Instanzen für den MetaKernelGateway."""

    notebooks: dict[str, NotebookDom] = field(default_factory=dict)

    def register(self, dom: NotebookDom) -> NotebookDom:
        self.notebooks[dom.dom_id] = dom
        return dom

    def get(self, dom_id: str) -> NotebookDom:
        if dom_id not in self.notebooks:
            raise KeyError(f"Unbekanntes Notebook-DOM: '{dom_id}'")
        return self.notebooks[dom_id]

    def list_summary(self) -> dict[str, dict[str, Any]]:
        return {
            dom_id: {
                "cells_count": len(dom.nb.cells),
                "exporters": list(dom.exporters.keys()),
            }
            for dom_id, dom in self.notebooks.items()
        }


def attach_notebook_dom_to_gateway(
    gateway: Any,
    registry: NotebookDomRegistry | None = None,
) -> NotebookDomRegistry:
    """Hängt eine NotebookDomRegistry und Hilfsmethoden an einen bestehenden MetaKernelGateway."""
    reg = registry or NotebookDomRegistry()
    gateway.notebook_registry = reg
    gateway.store["$.ipynb_doms"] = reg.list_summary()

    def query_notebook(dom_id: str, path_expr: str = "$", default: Any = None) -> dict[str, Any]:
        dom = reg.get(dom_id)
        value = dom.query_jsonpath(path_expr, default=default)
        return {
            "ok": True,
            "dom_id": dom_id,
            "path": path_expr,
            "result": value,
        }

    def export_notebook(dom_id: str, fmt: str = "html") -> dict[str, Any]:
        dom = reg.get(dom_id)
        exported = dom.export(fmt=fmt)
        return {
            "ok": True,
            **exported,
        }

    def append_notebook_cell(
        dom_id: str,
        cell_type: str,
        source: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        dom = reg.get(dom_id)
        if cell_type == "code":
            idx = dom.add_code_cell(source=source, metadata=metadata)
        elif cell_type == "markdown":
            idx = dom.add_markdown_cell(source=source, metadata=metadata)
        else:
            raise ValueError(f"Nicht unterstützter cell_type: '{cell_type}' (erwartet 'code' oder 'markdown').")
        gateway.store["$.ipynb_doms"] = reg.list_summary()
        return {
            "ok": True,
            "dom_id": dom_id,
            "cell_type": cell_type,
            "cell_index": idx,
            "cells_count": len(dom.nb.cells),
        }

    gateway.query_notebook = query_notebook
    gateway.export_notebook = export_notebook
    gateway.append_notebook_cell = append_notebook_cell
    return reg
