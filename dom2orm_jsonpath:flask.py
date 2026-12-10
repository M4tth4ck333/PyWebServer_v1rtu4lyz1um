from __future__ import annotations

import datetime
import json
import os
from collections.abc import MutableMapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from flask import Flask, abort, jsonify, render_template_string, request, send_from_directory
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
                    return default
                continue
            if "[" in part and part.endswith("]"):
                key, idx_str = part[:-1].split("[", 1)
                try:
                    idx = int(idx_str)
                    container = curr[key] if key else curr
                    curr = container[idx]
                except (KeyError, IndexError, TypeError, ValueError):
                    return default
            else:
                if isinstance(curr, list):
                    curr = [item[part] for item in curr if isinstance(item, dict) and part in item]
                elif isinstance(curr, dict) and part in curr:
                    curr = curr[part]
                else:
                    return default
        return curr

    def export(self, fmt: str = "html") -> dict[str, Any]:
        if fmt not in self.exporters:
            raise KeyError(f"Unbekanntes Export-Format '{fmt}'. Verfügbar: {list(self.exporters.keys())}")
        content = self.exporters[fmt](self.nb)
        return {"dom_id": self.dom_id, "format": fmt, "content": content}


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


class LocalMetaKernelGateway:
    """Leichtgewichtiger Gateway-Store für lokale DOM2ORM- und Notebook-Zustände."""

    def __init__(self) -> None:
        self.store: dict[str, Any] = {}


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
            raise ValueError(
                f"Nicht unterstützter cell_type: '{cell_type}' (erwartet 'code' oder 'markdown')."
            )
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


# --- 2. DOM2ORM + JSONPath Persistence ---
class DomElementRecord(Base):
    __tablename__ = "dom_elements"

    id = Column(Integer, primary_key=True)
    doc_id = Column(String, index=True, nullable=False)
    node_id = Column(String, index=True, nullable=False)
    parent_id = Column(String, nullable=True)
    tag = Column(String, nullable=False)
    text = Column(Text, default="")
    attrs_json = Column(Text, default="{}")
    updated_at = Column(DateTime, default=datetime.datetime.now)


class JsonPathDocument(MutableMapping):
    def __init__(self, doc_id: str, data: dict[str, Any] | None = None) -> None:
        self.doc_id = doc_id
        self._data: dict[str, Any] = data if data is not None else {"nodes": {}}

    @property
    def data(self) -> dict[str, Any]:
        return self._data

    def __getitem__(self, key: str) -> Any:
        key_str = str(key)
        return self.query(key_str) if key_str.startswith("$") else self._data[key_str]

    def __setitem__(self, key: str, value: Any) -> None:
        key_str = str(key)
        if key_str.startswith("$"):
            self.set_path(key_str, value)
        else:
            self._data[key_str] = value

    def __delitem__(self, key: str) -> None:
        del self._data[str(key)]

    def __iter__(self):
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def query(self, path: str) -> Any:
        if path == "$":
            return self._data
        clean = path[2:] if path.startswith("$.") else path[1:]
        current: Any = self._data
        for part in clean.split("."):
            if not part:
                continue
            if part == "*":
                if isinstance(current, dict):
                    current = list(current.values())
                elif isinstance(current, list):
                    current = list(current)
                else:
                    raise KeyError(f"Wildcard '*' nicht anwendbar auf {type(current).__name__}")
                continue
            if "[" in part and part.endswith("]"):
                key, idx_str = part[:-1].split("[", 1)
                idx = int(idx_str)
                container = current[key] if key else current
                current = container[idx]
            else:
                if isinstance(current, list):
                    current = [item[part] for item in current if isinstance(item, dict) and part in item]
                else:
                    current = current[part]
        return current

    def set_path(self, path: str, value: Any) -> None:
        clean = path[2:] if path.startswith("$.") else path[1:]
        parts = [p for p in clean.split(".") if p]
        if not parts:
            if isinstance(value, dict):
                self._data = value
            return
        curr: Any = self._data
        for part in parts[:-1]:
            if part not in curr or not isinstance(curr[part], dict):
                curr[part] = {}
            curr = curr[part]
        curr[parts[-1]] = value


class Dom2OrmMapper:
    def __init__(self, db_path: str = DB_PATH) -> None:
        self.engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False},
        )
        self.Session = sessionmaker(bind=self.engine)
        Base.metadata.create_all(self.engine)

    def dom_to_orm(self, doc_id: str, dom_tree: dict[str, Any]) -> JsonPathDocument:
        rows: list[dict[str, Any]] = []

        def _walk(node: dict[str, Any], parent_id: str | None) -> None:
            node_id = str(node.get("id") or f"el_{len(rows) + 1}")
            rows.append(
                {
                    "doc_id": doc_id,
                    "node_id": node_id,
                    "parent_id": parent_id,
                    "tag": str(node.get("tag", "div")),
                    "text": str(node.get("text", "")),
                    "attrs": dict(node.get("attrs") or {}),
                }
            )
            for child in node.get("children") or []:
                if isinstance(child, dict):
                    _walk(child, node_id)

        _walk(dom_tree, None)

        session = self.Session()
        try:
            session.query(DomElementRecord).filter_by(doc_id=doc_id).delete()
            now = datetime.datetime.now()
            for r in rows:
                session.add(
                    DomElementRecord(
                        doc_id=r["doc_id"],
                        node_id=r["node_id"],
                        parent_id=r["parent_id"],
                        tag=r["tag"],
                        text=r["text"],
                        attrs_json=json.dumps(r["attrs"]),
                        updated_at=now,
                    )
                )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

        return self.orm_to_jsonpath(doc_id)

    def orm_to_jsonpath(self, doc_id: str) -> JsonPathDocument:
        session = self.Session()
        try:
            records = (
                session.query(DomElementRecord)
                .filter_by(doc_id=doc_id)
                .order_by(DomElementRecord.id)
                .all()
            )
            nodes_map: dict[str, Any] = {}
            for rec in records:
                nodes_map[rec.node_id] = {
                    "id": rec.node_id,
                    "parent_id": rec.parent_id,
                    "tag": rec.tag,
                    "text": rec.text,
                    "attrs": json.loads(rec.attrs_json or "{}"),
                }
            return JsonPathDocument(doc_id, {"doc_id": doc_id, "nodes": nodes_map})
        finally:
            session.close()


# --- 3. Flask Backend + File Server im selben Verzeichnis ---
app = Flask(__name__)
mapper = Dom2OrmMapper(DB_PATH)
gateway = LocalMetaKernelGateway()
registry = attach_notebook_dom_to_gateway(gateway, NotebookDomRegistry())


def _resolve_in_base_dir(rel_path: str = "") -> Path:
    target = (BASE_DIR / rel_path).resolve()
    if target != BASE_DIR and BASE_DIR not in target.parents:
        abort(403, description="Pfad außerhalb des Arbeitsverzeichnisses ist nicht erlaubt.")
    return target


@app.route("/files/", defaults={"rel_path": ""})
@app.route("/files/<path:rel_path>")
def serve_local_dir(rel_path: str):
    target = _resolve_in_base_dir(rel_path)
    if not target.exists():
        abort(404)
    if target.is_dir():
        entries = [
            {
                "name": entry.name,
                "path": f"/files/{entry.relative_to(BASE_DIR).as_posix()}",
                "is_dir": entry.is_dir(),
                "size": entry.stat().st_size if entry.is_file() else None,
            }
            for entry in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        ]
        return jsonify({"root": str(BASE_DIR), "current": f"/files/{rel_path}".rstrip("/"), "entries": entries})
    return send_from_directory(str(target.parent), target.name, as_attachment=False)


@app.route("/api/notebooks", methods=["GET", "POST"])
def api_notebooks():
    if request.method == "POST":
        payload = request.get_json(force=True, silent=True) or {}
        dom_id = str(payload.get("dom_id") or "local_nb")
        dom = registry.notebooks.get(dom_id) or registry.register(NotebookDom(dom_id=dom_id))
        if "cell_type" in payload and "source" in payload:
            res = gateway.append_notebook_cell(
                dom_id=dom_id,
                cell_type=str(payload["cell_type"]),
                source=str(payload["source"]),
                metadata=payload.get("metadata"),
            )
            mapper.dom_to_orm(dom_id, dom.to_tree())
            return jsonify(res), 201
        mapper.dom_to_orm(dom_id, dom.to_tree())
        return jsonify({"ok": True, "dom_id": dom_id, "summary": registry.list_summary()[dom_id]}), 201

    return jsonify({"notebooks": registry.list_summary(), "store_key": gateway.store.get("$.ipynb_doms")})


@app.route("/api/notebooks/<dom_id>/query")
def api_notebook_query(dom_id: str):
    path_expr = request.args.get("path", "$")
    try:
        return jsonify(gateway.query_notebook(dom_id=dom_id, path_expr=path_expr))
    except KeyError as exc:
        return jsonify({"error": str(exc)}), 404


@app.route("/api/notebooks/<dom_id>/export")
def api_notebook_export(dom_id: str):
    fmt = request.args.get("fmt", "html")
    try:
        return jsonify(gateway.export_notebook(dom_id=dom_id, fmt=fmt))
    except (KeyError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/dom2orm/<doc_id>", methods=["GET", "POST"])
def api_dom2orm(doc_id: str):
    if request.method == "POST":
        payload = request.get_json(force=True, silent=True) or {}
        if "dom_id" in payload and payload["dom_id"] in registry.notebooks:
            dom_tree = registry.get(payload["dom_id"]).to_tree()
        else:
            dom_tree = payload.get("dom") or {
                "id": doc_id,
                "tag": "div",
                "text": str(BASE_DIR),
                "children": [],
            }
        doc = mapper.dom_to_orm(doc_id, dom_tree)
        return jsonify({"doc_id": doc_id, "document": doc.data}), 201

    doc = mapper.orm_to_jsonpath(doc_id)
    return jsonify({"doc_id": doc_id, "document": doc.data})


@app.route("/api/jsonpath/<doc_id>")
def api_jsonpath(doc_id: str):
    expr = request.args.get("path", "$")
    doc = mapper.orm_to_jsonpath(doc_id)
    try:
        return jsonify({"doc_id": doc_id, "path": expr, "result": doc.query(expr)})
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc), "path": expr}), 400


@app.route("/")
def index_page():
    return render_template_string(
        """
        <!doctype html>
        <html lang="de">
        <head><meta charset="utf-8"><title>DOM2ORM · JSONPath · NotebookDom · Flask</title></head>
        <body style="background:#181322;color:#fff0f5;font-family:monospace;padding:24px;">
          <h1>DOM2ORM · JSONPath · NotebookDom · Flask File Server</h1>
          <p style="color:#bde0fe;">Verzeichnis: {{ base_dir }}</p>
          <ul>
            <li><a href="/files/" style="color:#bde0fe;">Dateien im selben Verzeichnis (/files/)</a></li>
            <li><a href="/api/notebooks" style="color:#ff8fab;">Registrierte NotebookDoms (/api/notebooks)</a></li>
            <li><a href="/api/dom2orm/local_workspace" style="color:#bde0fe;">DOM2ORM (/api/dom2orm/local_workspace)</a></li>
            <li><a href="/api/jsonpath/local_workspace?path=$.nodes.*" style="color:#bde0fe;">JSONPath Query (/api/jsonpath/local_workspace?path=$.nodes.*)</a></li>
          </ul>
        </body>
        </html>
        """,
        base_dir=str(BASE_DIR),
    )


def bootstrap_local_dir() -> None:
    """Registriert lokale .ipynb-Dateien und spiegelt das Verzeichnis in DOM2ORM."""
    children: list[dict[str, Any]] = []
    for idx, entry in enumerate(sorted(BASE_DIR.iterdir(), key=lambda p: p.name.lower())):
        if entry.is_file():
            children.append(
                {
                    "id": f"file_{idx}",
                    "tag": "file",
                    "text": entry.name,
                    "attrs": {"url": f"/files/{entry.name}"},
                }
            )
            if entry.suffix == ".ipynb":
                nb_dom = registry.register(NotebookDom(dom_id=entry.stem, nb_path=entry))
                mapper.dom_to_orm(entry.stem, nb_dom.to_tree())

    if not registry.notebooks:
        default_dom = registry.register(NotebookDom(dom_id="local_nb"))
        default_dom.add_markdown_cell(f"# Workspace: {BASE_DIR.name}")
        mapper.dom_to_orm("local_nb", default_dom.to_tree())

    gateway.store["$.ipynb_doms"] = registry.list_summary()
    mapper.dom_to_orm(
        "local_workspace",
        {"id": "workspace_root", "tag": "dir", "text": BASE_DIR.name, "children": children},
    )


if __name__ == "__main__":
    bootstrap_local_dir()
    app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=False)
