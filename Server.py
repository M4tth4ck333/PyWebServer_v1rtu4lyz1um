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
