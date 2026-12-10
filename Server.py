import datetime
import json
import os
import threading
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any

from cheroot import wsgi
from flask import Flask, jsonify, render_template
from socketify import App
from sqlalchemy import Column, DateTime, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = os.environ.get("V1RTU4LYZ1UM_DB_PATH", str(BASE_DIR / "v1rtu4lyz1um.db"))
FLASK_PORT = int(os.environ.get("FLASK_PORT", "5000"))
SOCKETIFY_PORT = int(os.environ.get("SOCKETIFY_PORT", "8080"))
CHEROOT_PORT = int(os.environ.get("CHEROOT_PORT", "8081"))

# --- 1. Dunder-Overlay & JSONPath NodeGraph ---
Base = declarative_base()


class NodeGraphNode(MutableMapping):
    """Dunder-Overlay für JSONPath-Traversierung und direkte Schlüssel-Operationen."""

    def __init__(self, node_id: str, data: dict[str, Any] | None = None) -> None:
        self.id = node_id
        self._data: dict[str, Any] = data if data is not None else {}

    @property
    def data(self) -> dict[str, Any]:
        return self._data

    def __getitem__(self, key: str) -> Any:
        key_str = str(key)
        if key_str.startswith("$"):
            return self._resolve_path(key_str)
        return self._data[key_str]

    def __setitem__(self, key: str, value: Any) -> None:
        key_str = str(key)
        if key_str.startswith("$"):
            self._mutate_path(key_str, value)
        else:
            self._data[key_str] = value

    def __delitem__(self, key: str) -> None:
        del self._data[str(key)]

    def __iter__(self):
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def _resolve_path(self, path: str) -> Any:
        if path == "$":
            return self._data
        clean_path = path[2:] if path.startswith("$.") else path[1:]
        current: Any = self._data
        for part in clean_path.split("."):
            if not part:
                continue
            if "[" in part and part.endswith("]"):
                key, idx_str = part[:-1].split("[", 1)
                idx = int(idx_str)
                container = current[key] if key else current
                current = container[idx]
            else:
                current = current[part]
        return current

    def _mutate_path(self, path: str, value: Any) -> None:
        clean_path = path[2:] if path.startswith("$.") else path[1:]
        parts = [p for p in clean_path.split(".") if p]
        if not parts:
            if isinstance(value, dict):
                self._data = value
            return

        curr: Any = self._data
        for part in parts[:-1]:
            if "[" in part and part.endswith("]"):
                key, idx_str = part[:-1].split("[", 1)
                curr = curr[key][int(idx_str)]
            else:
                if part not in curr or not isinstance(curr[part], dict):
                    curr[part] = {}
                curr = curr[part]

        last = parts[-1]
        if "[" in last and last.endswith("]"):
            key, idx_str = last[:-1].split("[", 1)
            curr[key][int(idx_str)] = value
        else:
            curr[last] = value


# --- 2. SQLAlchemy Persistence ---
class SystemNodeRecord(Base):
    __tablename__ = "system_node_records"

    id = Column(Integer, primary_key=True)
    node_id = Column(String, unique=True, nullable=False)
    payload = Column(Text)
    updated_at = Column(DateTime, default=datetime.datetime.now)


class DBManager:
    def __init__(self, db_path: str = DB_PATH) -> None:
        self.engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False},
        )
        self.Session = sessionmaker(bind=self.engine)
        Base.metadata.create_all(self.engine)

    def save_node(self, node: NodeGraphNode) -> None:
        session = self.Session()
        try:
            serialized = json.dumps(node.data)
            now = datetime.datetime.now()
            existing = session.query(SystemNodeRecord).filter_by(node_id=node.id).first()
            if existing:
                existing.payload = serialized
                existing.updated_at = now
            else:
                record = SystemNodeRecord(node_id=node.id, payload=serialized, updated_at=now)
                session.add(record)
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def load_node(self, node_id: str) -> NodeGraphNode | None:
        session = self.Session()
        try:
            record = session.query(SystemNodeRecord).filter_by(node_id=node_id).first()
            if record and record.payload:
                return NodeGraphNode(node_id, json.loads(record.payload))
            return None
        finally:
            session.close()


db = DBManager()

# --- 3. Flask App ---
flask_app = Flask(__name__)


@flask_app.route("/")
def index():
    return render_template("index.html")


@flask_app.route("/api/status")
def flask_status():
    return jsonify({
        "status": "online",
        "game_mode": "AR-XAI-OpenWorld",
        "discovery": "Riemannian Manifold Exploration",
        "domain": "v1rtu4lyz1um.com",
    })


def run_flask_server() -> None:
    print(f"[Flask] App aktiv auf http://localhost:{FLASK_PORT}")
    flask_app.run(host="0.0.0.0", port=FLASK_PORT, debug=False, use_reloader=False)


# --- 4. Socketify App (High-Performance Core) ---
def run_socketify_server() -> None:
    app = App()

    def get_node_handler(res, _req):
        node_id = "reaktor_node_1"
        node = db.load_node(node_id)
        if not node:
            node = NodeGraphNode(
                node_id,
                {
                    "system": "v1rtu4lyz1um_reaktor",
                    "matrix": {"coordinates": [56.0, 1.618, 3.1415]},
                },
            )
            db.save_node(node)

        res.write_header("Content-Type", "application/json")
        res.write_header("Access-Control-Allow-Origin", "*")
        res.end(json.dumps(node.data))

    app.get("/api/node", get_node_handler)
    print(f"[Socketify] High-Performance Gateway aktiv auf http://localhost:{SOCKETIFY_PORT}")
    app.listen(SOCKETIFY_PORT, lambda _config: None)
    app.run()


# --- 5. Cheroot WSGI App ---
def cheroot_wsgi_app(environ, start_response):
    path = environ.get("PATH_INFO", "")
    if path == "/api/health":
        data = {
            "status": "healthy",
            "engine": "cheroot + socketify + flask",
            "domain": "v1rtu4lyz1um.com",
        }
        body = json.dumps(data).encode("utf-8")
        start_response(
            "200 OK",
            [("Content-Type", "application/json"), ("Access-Control-Allow-Origin", "*")],
        )
        return [body]
    body = json.dumps({"error": "Not Found", "path": path}).encode("utf-8")
    start_response("404 Not Found", [("Content-Type", "application/json")])
    return [body]


def run_cheroot_server() -> None:
    server = wsgi.Server(("127.0.0.1", CHEROOT_PORT), cheroot_wsgi_app)
    print(f"[Cheroot] WSGI Server aktiv auf http://127.0.0.1:{CHEROOT_PORT}")
    try:
        server.start()
    except KeyboardInterrupt:
        server.stop()


# --- 6. Multi-Server Orchestrierung ---
if __name__ == "__main__":
    t_flask = threading.Thread(target=run_flask_server, daemon=True)
    t_flask.start()

    t_cheroot = threading.Thread(target=run_cheroot_server, daemon=True)
    t_cheroot.start()

    run_socketify_server()
