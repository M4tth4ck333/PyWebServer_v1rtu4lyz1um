from __future__ import annotations

import base64
import datetime
import json
import os
import sys
import threading
from dataclasses import dataclass, field
from typing import Any

import pytest

try:
    from hostinger_api import ApiClient, Configuration
except ImportError:  # Fallback für isolierte Umgebungen ohne installiertes hostinger_api
    @dataclass
    class Configuration:  # type: ignore[no-redef]
        access_token: str | None = None
        verify_ssl: bool = True
        debug: bool = False
        proxy: str | None = None

    class ApiClient:  # type: ignore[no-redef]
        def __init__(self, configuration: Configuration | None = None) -> None:
            self.configuration = configuration or Configuration()
            self.default_headers: dict[str, str] = {}
            self.rest_client: Any = None


class _FallbackStore(dict[str, Any]):
    pass


class _FallbackDBManager:
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path


class _FallbackMetaKernelGateway:
    def __init__(self) -> None:
        self.store: dict[str, Any] = _FallbackStore()


class _FallbackSocketifyBridge:
    def __init__(self, db_manager: Any, root_node_id: str, domain: str) -> None:
        self.db_manager = db_manager
        self.root_node_id = root_node_id
        self.domain = domain

    def build_app(self) -> Any:
        raise NotImplementedError("PyWebServerSocketifyBridge im lokalen Fallback noch nicht angebunden.")


DBManager = globals().get("DBManager", _FallbackDBManager)
MetaKernelGateway = globals().get("MetaKernelGateway", _FallbackMetaKernelGateway)
PyWebServerSocketifyBridge = globals().get("PyWebServerSocketifyBridge", _FallbackSocketifyBridge)


def sanitize_headers(headers: dict[str, Any] | None) -> dict[str, Any]:
    """Entfernt sensible Auth-/Cookie-Header vor jeder Speicherung oder Ausgabe."""
    if not headers:
        return {}
    blocked = {"authorization", "proxy-authorization", "cookie", "set-cookie", "x-api-key"}
    return {
        str(k): ("<redacted>" if str(k).lower() in blocked else v)
        for k, v in headers.items()
    }


def encode_b64(data: bytes | str, *, url_safe: bool = False, encoding: str = "utf-8") -> str:
    raw = data.encode(encoding) if isinstance(data, str) else bytes(data)
    encoded = base64.urlsafe_b64encode(raw) if url_safe else base64.b64encode(raw)
    return encoded.decode("ascii")


def decode_b64(
    payload: str | bytes,
    *,
    url_safe: bool = False,
    as_text: bool = False,
    encoding: str = "utf-8",
) -> bytes | str:
    raw = payload.encode("ascii") if isinstance(payload, str) else bytes(payload)
    decoded = base64.urlsafe_b64decode(raw) if url_safe else base64.b64decode(raw)
    return decoded.decode(encoding) if as_text else decoded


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
    include_b64_preview: bool = False,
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
    token_value = client.configuration.access_token
    if token_value and "Authorization" not in req_headers:
        req_headers["Authorization"] = f"Bearer {token_value}"

    try:
        rest_resp = client.rest_client.request(
            method=method,
            url=url,
            headers=req_headers,
            body=body,
        )
        raw = rest_resp.read()
        raw_bytes = raw if isinstance(raw, (bytes, bytearray)) else b""
        payload: dict[str, Any] = {
            "configured": True,
            "ok": True,
            "checked_at": checked_at,
            "status": getattr(rest_resp, "status", None),
            "reason": getattr(rest_resp, "reason", None),
            "bytes_len": len(raw_bytes),
            "headers": sanitize_headers(dict(rest_resp.getheaders() or {})),
        }
        if include_b64_preview and raw_bytes:
            payload["body_b64"] = encode_b64(raw_bytes[:256])
        return payload
    except Exception as exc:  # noqa: BLE001
        err_text = str(exc)
        if token_value:
            err_text = err_text.replace(token_value, "<redacted>")
        return {
            "configured": True,
            "ok": False,
            "checked_at": checked_at,
            "status": getattr(exc, "status", None),
            "reason": getattr(exc, "reason", None),
            "error_type": type(exc).__name__,
            "error": err_text,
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


# --- Pytest-Teil ---
mod = sys.modules[__name__]


@dataclass
class _DummyConfig:
    access_token: str | None = None
    verify_ssl: bool = True
    debug: bool = True
    proxy: str | None = None


@dataclass
class _DummyResponse:
    status: int
    reason: str
    _payload: bytes
    _headers: dict[str, str] = field(default_factory=dict)

    def read(self) -> bytes:
        return self._payload

    def getheaders(self) -> dict[str, str]:
        return self._headers


class _DummyRestClient:
    def __init__(self, response: Any = None, exc: BaseException | None = None) -> None:
        self._response = response
        self._exc = exc
        self.last_call: dict[str, Any] = {}

    def request(self, method: str, url: str, headers: dict[str, str] | None = None, body: Any = None) -> Any:
        self.last_call = {"method": method, "url": url, "headers": headers, "body": body}
        if self._exc is not None:
            raise self._exc
        return self._response


class _DummyApiClient:
    def __init__(self, configuration: _DummyConfig, rest_client: Any = None) -> None:
        self.configuration = configuration
        self.default_headers: dict[str, str] = {}
        self.rest_client = rest_client or _DummyRestClient()


@pytest.fixture
def patch_hostinger_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mod, "Configuration", lambda access_token=None: _DummyConfig(access_token=access_token))
    monkeypatch.setattr(mod, "ApiClient", lambda configuration: _DummyApiClient(configuration=configuration))


def test_sanitize_headers_redacts_sensitive_keys() -> None:
    raw = {
        "Authorization": "Bearer secret-token",
        "Proxy-Authorization": "Basic abc",
        "Cookie": "sid=123",
        "X-Request-Id": "req-42",
    }
    cleaned = mod.sanitize_headers(raw)
    assert cleaned["Authorization"] == "<redacted>"
    assert cleaned["Proxy-Authorization"] == "<redacted>"
    assert cleaned["Cookie"] == "<redacted>"
    assert cleaned["X-Request-Id"] == "req-42"
    assert mod.sanitize_headers(None) == {}


def test_b64_roundtrip_standard_and_urlsafe() -> None:
    plain = "v1rtu4lyz1um / äöü +?="
    enc = mod.encode_b64(plain)
    assert mod.decode_b64(enc, as_text=True) == plain
    assert isinstance(mod.decode_b64(enc, as_text=False), bytes)

    raw_bytes = b"\x00\xff\xfb\xef"
    enc_url = mod.encode_b64(raw_bytes, url_safe=True)
    assert "+" not in enc_url and "/" not in enc_url
    assert mod.decode_b64(enc_url, url_safe=True) == raw_bytes


def test_create_hostinger_client_env_and_overrides(
    monkeypatch: pytest.MonkeyPatch, patch_hostinger_sdk: None
) -> None:
    monkeypatch.delenv("HOSTINGER_API_TOKEN", raising=False)
    assert mod.create_hostinger_client() is None

    monkeypatch.setenv("HOSTINGER_API_TOKEN", "env-secret-tok")
    client = mod.create_hostinger_client(proxy_url="socks5h://127.0.0.1:9050", verify_ssl=True)
    assert client is not None
    assert client.configuration.access_token == "env-secret-tok"
    assert client.configuration.proxy == "socks5h://127.0.0.1:9050"
    assert client.configuration.verify_ssl is True
    assert client.configuration.debug is False
    assert client.default_headers["X-Gateway-Stack"] == "v1rtu4lyz1um-metakernel-socketify"


def test_probe_hostinger_rest_success_and_error_redaction(patch_hostinger_sdk: None) -> None:
    unconfigured = mod.probe_hostinger_rest(None, "https://api.hostinger.test/v1/domains")
    assert unconfigured["configured"] is False

    cfg = _DummyConfig(access_token="top-secret-123")
    resp = _DummyResponse(
        status=200,
        reason="OK",
        _payload=b"hello-gateway",
        _headers={"Authorization": "Bearer leak", "Server": "nginx"},
    )
    client = _DummyApiClient(cfg, rest_client=_DummyRestClient(response=resp))
    ok_res = mod.probe_hostinger_rest(client, "https://api.hostinger.test/v1/domains", include_b64_preview=True)
    assert ok_res["ok"] is True
    assert ok_res["status"] == 200
    assert ok_res["bytes_len"] == len(b"hello-gateway")
    assert ok_res["headers"]["Authorization"] == "<redacted>"
    assert ok_res["headers"]["Server"] == "nginx"
    assert ok_res["body_b64"] == mod.encode_b64(b"hello-gateway")

    failing_client = _DummyApiClient(
        cfg,
        rest_client=_DummyRestClient(exc=RuntimeError("boom with top-secret-123 inside")),
    )
    err_res = mod.probe_hostinger_rest(failing_client, "https://api.hostinger.test/v1/domains")
    assert err_res["ok"] is False
    assert "top-secret-123" not in err_res["error"]
    assert "<redacted>" in err_res["error"]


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
