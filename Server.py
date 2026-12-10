from __future__ import annotations

import datetime
import json
import os
import threading
from dataclasses import dataclass, field
from typing import Any

from hostinger_api import ApiClient, Configuration


def _sanitize_headers(headers: dict[str, Any] | None) -> dict[str, Any]:
    """Entfernt sensible Auth-/Cookie-Header vor jeder Speicherung oder Ausgabe."""
    if not headers:
        return {}
    blocked = {"authorization", "proxy-authorization", "cookie", "set-cookie", "x-api-key"}
    return {
        str(k): ("<redacted>" if str(k).lower() in blocked else v)
        for k, v in headers.items()
    }


def create_hostinger_client(
    token: str | None = None,
    proxy_url: str | None = None,
    verify_ssl: bool = True,
) -> ApiClient | None:
    """Initialisiert den hostinger_api-Client aus Token und optionalem Proxy/TLS."""
    resolved_token = token if token is not None else os.environ.get("HOSTINGER_API_TOKEN")
    if not resolved_token:
        return None

    cfg = Configuration(access_token=resolved_token)
    cfg.verify_ssl = bool(verify_ssl)
    cfg.debug = False
    if proxy_url:
        cfg.proxy = proxy_url

    client = ApiClient(configuration=cfg)
    client.default_headers["X-Gateway-Stack"] = "v1rtu4lyz1um-metakernel-socketify"
    return client


def probe_hostinger_rest(
    client: ApiClient | None,
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: Any = None,
) -> dict[str, Any]:
    """Führt einen Transport-Check aus und protokolliert bei Fehlern nur Statusdaten."""
    checked_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    if client is None:
        return {
            "configured": False,
            "checked_at": checked_at,
            "note": "Kein HOSTINGER_API_TOKEN gesetzt; Hosting-Check übersprungen.",
        }

    req_headers = dict(client.default_headers)
    if headers:
        req_headers.update(headers)
    if client.configuration.access_token and "Authorization" not in req_headers:
        req_headers["Authorization"] = f"Bearer {client.configuration.access_token}"

    try:
        rest_resp = client.rest_client.request(
            method=method,
            url=url,
            headers=req_headers,
            body=body,
        )
        raw = rest_resp.read()
        return {
            "configured": True,
            "checked_at": checked_at,
            "status": getattr(rest_resp, "status", None),
            "reason": getattr(rest_resp, "reason", None),
            "bytes_len": len(raw) if raw is not None else 0,
            "headers": _sanitize_headers(dict(rest_resp.getheaders() or {})),
        }
    except Exception as exc:  # noqa: BLE001
        status = getattr(exc, "status", None)
        reason = getattr(exc, "reason", None)
        return {
            "configured": True,
            "checked_at": checked_at,
            "ok": False,
            "status": status,
            "reason": reason,
            "error_type": type(exc).__name__,
            "error": str(exc).replace(client.configuration.access_token or "", "<redacted>"),
        }


@dataclass
class CombinedGatewayLauncher:
    """Startet MetaKernelGateway, PyWebServerSocketifyBridge und hostinger_api gemeinsam."""

    db_path: str = "v1rtu4lyz1um.db"
    root_node_id: str = "reaktor_node_1"
    domain: str = "v1rtu4lyz1um.com"
    socketify_port: int = 8080
    hostinger_token: str | None = None
    proxy_url: str | None = None
    verify_ssl: bool = True

    gateway: Any = field(default=None, init=False)
    db: Any = field(default=None, init=False)
    bridge: Any = field(default=None, init=False)
    hostinger_client: ApiClient | None = field(default=None, init=False)
    _socketify_app: Any = field(default=None, init=False, repr=False)
    _worker_thread: threading.Thread | None = field(default=None, init=False, repr=False)

    def setup(self) -> None:
        self.db = DBManager(db_path=self.db_path)
        self.gateway = MetaKernelGateway()
        self.bridge = PyWebServerSocketifyBridge(
            db_manager=self.db,
            root_node_id=self.root_node_id,
            domain=self.domain,
        )
        self.hostinger_client = create_hostinger_client(
            token=self.hostinger_token,
            proxy_url=self.proxy_url,
            verify_ssl=self.verify_ssl,
        )

        self.gateway.store["$.hosting"] = {
            "domain": self.domain,
            "sdk_ready": self.hostinger_client is not None,
            "proxy_configured": bool(self.proxy_url),
            "verify_ssl": bool(self.verify_ssl),
        }

    def sync_hosting_probe(self, probe_url: str | None = None) -> dict[str, Any]:
        info = (
            probe_hostinger_rest(self.hostinger_client, probe_url)
            if probe_url
            else {
                "configured": self.hostinger_client is not None,
                "domain": self.domain,
                "checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }
        )
        self.gateway.store["$.hosting.last_probe"] = info
        return info

    def start_socketify_background(self) -> threading.Thread:
        if self.bridge is None:
            self.setup()
        self._socketify_app = self.bridge.build_app()

        def _run() -> None:
            print(f"[Socketify+MetaKernel] Starte auf Port {self.socketify_port} für {self.domain}")
            self._socketify_app.listen(self.socketify_port, lambda _cfg: None)
            self._socketify_app.run()

        self._worker_thread = threading.Thread(target=_run, daemon=True)
        self._worker_thread.start()
        return self._worker_thread

    def run_blocking(self) -> None:
        if self.bridge is None:
            self.setup()
        self._socketify_app = self.bridge.build_app()
        print(f"[Socketify+MetaKernel] Läuft blockierend auf Port {self.socketify_port} für {self.domain}")
        self._socketify_app.listen(self.socketify_port, lambda _cfg: None)
        self._socketify_app.run()


if __name__ == "__main__":
    launcher = CombinedGatewayLauncher(
        db_path="v1rtu4lyz1um.db",
        root_node_id="reaktor_node_1",
        domain="v1rtu4lyz1um.com",
        socketify_port=8080,
        hostinger_token=os.environ.get("HOSTINGER_API_TOKEN"),
        proxy_url=os.environ.get("HOSTINGER_PROXY_URL"),
        verify_ssl=True,
    )
    launcher.setup()
    probe = launcher.sync_hosting_probe(os.environ.get("HOSTINGER_PROBE_URL"))
    print("Hosting-Status:", json.dumps(probe, indent=2, default=str))
    launcher.run_blocking()
