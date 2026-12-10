from __future__ import annotations

import datetime
import json
import os
import threading
from dataclasses import dataclass, field
from typing import Any

from hostinger_api import ApiClient, Configuration


def create_hostinger_client(
    token: str | None = None,
    proxy_url: str | None = None,
    verify_ssl: bool = True,
) -> ApiClient | None:
    """Initialisiert den hostinger_api-Client aus Token und optionalem Proxy/TLS."""
    resolved_token = token or os.environ.get("HOSTINGER_API_TOKEN")
    if not resolved_token:
        return None

    cfg = Configuration(access_token=resolved_token)
    cfg.verify_ssl = verify_ssl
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
    """Führt einen Transport-Check über RESTClientObject aus und gibt Metadaten zurück."""
    if client is None:
        return {
            "configured": False,
            "checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "note": "Kein HOSTINGER_API_TOKEN gesetzt; Hosting-Check übersprungen.",
        }

    req_headers = dict(client.default_headers)
    if headers:
        req_headers.update(headers)
    if client.configuration.access_token and "Authorization" not in req_headers:
        req_headers["Authorization"] = f"Bearer {client.configuration.access_token}"

    rest_resp = client.rest_client.request(
        method=method,
        url=url,
        headers=req_headers,
        body=body,
    )
    raw = rest_resp.read()
    return {
        "configured": True,
        "checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "status": rest_resp.status,
        "reason": rest_resp.reason,
        "bytes_len": len(raw) if raw is not None else 0,
        "headers": dict(rest_resp.getheaders() or {}),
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

        # Hosting-Status im MetaKernel-Store verankern
        self.gateway.store["$.hosting"] = {
            "domain": self.domain,
            "sdk_ready": self.hostinger_client is not None,
            "proxy": self.proxy_url,
            "verify_ssl": self.verify_ssl,
        }

    def sync_hosting_probe(self, probe_url: str | None = None) -> dict[str, Any]:
        info = probe_hostinger_rest(self.hostinger_client, probe_url) if probe_url else {
            "configured": self.hostinger_client is not None,
            "domain": self.domain,
            "checked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }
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
        proxy_url=os.environ.get("HOSTINGER_PROXY_URL"),  # z. B. "socks5h://127.0.0.1:9050"
        verify_ssl=True,
    )
    launcher.setup()
    probe = launcher.sync_hosting_probe(os.environ.get("HOSTINGER_PROBE_URL"))
    print("Hosting-Status:", json.dumps(probe, indent=2, default=str))
    launcher.run_blocking()
<!DOCTYPE html>
<html lang="de">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>v1rtu4lyz1um · Cute SDL Playground</title>
  <style>
    :root {
      --bg: #181322;
      --card: #221a30;
      --accent: #ff8fab;
      --accent-2: #bde0fe;
      --gold: #ffd166;
      --text: #fff0f5;
      --muted: #c9b8d9;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
      background: radial-gradient(circle at top, #2a1f3d 0%, var(--bg) 70%);
      color: var(--text);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 24px;
    }
    .shell {
      width: 100%;
      max-width: 780px;
      background: var(--card);
      border: 2px solid var(--accent);
      border-radius: 22px;
      padding: 22px;
      box-shadow: 0 14px 36px rgba(255, 143, 171, 0.16);
      display: grid;
      gap: 16px;
    }
    .topbar {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
    }
    .title {
      margin: 0;
      font-size: 20px;
      color: var(--accent);
    }
    .pill {
      background: #161020;
      border: 1px solid var(--accent-2);
      color: var(--accent-2);
      padding: 5px 12px;
      border-radius: 999px;
      font-size: 12px;
    }
    canvas {
      width: 100%;
      max-height: 260px;
      border-radius: 16px;
      border: 2px solid #3c2d54;
      background: #130e1c;
      display: block;
    }
    .controls {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
    }
    button {
      border: none;
      border-radius: 999px;
      padding: 10px 16px;
      font-family: inherit;
      font-weight: bold;
      cursor: pointer;
      transition: transform 120ms ease, filter 120ms ease;
    }
    button:hover { transform: translateY(-1px); filter: brightness(1.06); }
    .btn-pink { background: var(--accent); color: #181322; }
    .btn-soft { background: #161020; color: var(--text); border: 1px solid var(--accent-2); }
    pre {
      margin: 0;
      background: #130e1c;
      border: 1px solid #332648;
      border-radius: 14px;
      padding: 12px;
      font-size: 12px;
      color: var(--accent-2);
      overflow-x: auto;
    }
  </style>
</head>
<body>
  <main class="shell">
    <div class="topbar">
      <h1 class="title">♡ SDL Cute Cartridge · v1rtu4lyz1um</h1>
      <span class="pill" id="status-pill">Frame #1 · Mood: happy_pixel</span>
    </div>

    <canvas id="sdl-canvas" width="480" height="220"></canvas>

    <div class="controls">
      <button class="btn-pink" onclick="stepCuteFrame()">✦ Nächster SDL-Tick</button>
      <button class="btn-soft" onclick="toggleAutoPlay()" id="auto-btn">▶ Auto-Loop</button>
      <button class="btn-soft" onclick="cycleMood()">♡ Mood wechseln</button>
      <button class="btn-soft" onclick="spawnHeart()">✿ Herzchen-Sprite</button>
    </div>

    <pre id="dom-preview"></pre>
  </main>

  <script>
    const moods = ["happy_pixel", "cozy_crt", "starry_sdl"];
    let frame = 1;
    let moodIdx = 0;
    let autoTimer = null;
    let extraSprites = [];

    const canvas = document.getElementById("sdl-canvas");
    const ctx = canvas.getContext("2d");

    function getStateDom() {
      return {
        subsystem: "SDL",
        repo: "M4tth4ck333/SDL",
        frame,
        mood: moods[moodIdx],
        cute_sprite: "(^._.^)~♪",
        sprites_count: 2 + extraSprites.length,
        jsonpath_sample: "$.cute_sprite"
      };
    }

    function drawScene() {
      const mood = moods[moodIdx];
      ctx.clearRect(0, 0, canvas.width, canvas.height);

      // Sanfter Raster-Hintergrund im SDL-Stil
      ctx.strokeStyle = "#261b38";
      ctx.lineWidth = 1;
      for (let x = 0; x < canvas.width; x += 24) {
        ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, canvas.height); ctx.stroke();
      }
      for (let y = 0; y < canvas.height; y += 24) {
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(canvas.width, y); ctx.stroke();
      }

      // Funkelnde Sterne
      ctx.fillStyle = "#ffd166";
      ctx.font = "18px monospace";
      for (let i = 0; i < 6; i++) {
        const sx = 40 + ((i * 77 + frame * 7) % (canvas.width - 60));
        const sy = 28 + ((i * 39) % 70);
        ctx.fillText(i % 2 === 0 ? "✦" : "✧", sx, sy);
      }

      // Niedliches Haupt-Sprite
      const bobY = Math.sin(frame * 0.35) * 8;
      const spriteX = 70 + ((frame * 14) % (canvas.width - 210));
      const spriteY = 122 + bobY;

      ctx.fillStyle = "#2f2245";
      ctx.strokeStyle = "#ff8fab";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.roundRect(spriteX - 16, spriteY - 34, 138, 48, 16);
      ctx.fill();
      ctx.stroke();

      ctx.fillStyle = "#ff8fab";
      ctx.font = "bold 20px monospace";
      ctx.fillText("(^._.^)~♪", spriteX, spriteY - 4);

      // Extra-Sprites
      extraSprites.forEach((sp, idx) => {
        ctx.fillStyle = idx % 2 === 0 ? "#ff8fab" : "#bde0fe";
        ctx.font = "18px monospace";
        ctx.fillText(sp.glyph, sp.x, sp.y + Math.cos(frame * 0.3 + idx) * 5);
      });

      document.getElementById("status-pill").textContent = `Frame #${frame} · Mood: ${mood}`;
      document.getElementById("dom-preview").textContent = JSON.stringify(getStateDom(), null, 2);
    }

    function stepCuteFrame() {
      frame += 1;
      drawScene();
    }

    function cycleMood() {
      moodIdx = (moodIdx + 1) % moods.length;
      drawScene();
    }

    function spawnHeart() {
      extraSprites.push({
        glyph: extraSprites.length % 2 === 0 ? "♡" : "✿",
        x: 36 + ((extraSprites.length * 68) % (canvas.width - 70)),
        y: 52 + ((extraSprites.length * 37) % 120)
      });
      drawScene();
    }

    function toggleAutoPlay() {
      const btn = document.getElementById("auto-btn");
      if (autoTimer) {
        clearInterval(autoTimer);
        autoTimer = null;
        btn.textContent = "▶ Auto-Loop";
      } else {
        autoTimer = setInterval(stepCuteFrame, 180);
        btn.textContent = "⏸ Pause";
      }
    }

    drawScene();
  </script>
</body>
</html>
