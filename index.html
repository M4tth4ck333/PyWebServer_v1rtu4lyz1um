from __future__ import annotations

from pathlib import Path
from reactpy import component, html, run, use_state

BASE_DIR = Path(__file__).resolve().parent

CLIENT_JS = """
(() => {
  const out = document.getElementById("js-bridge-output");
  const canvas = document.getElementById("v1rtu4lyz1um-canvas");
  if (!canvas || !out) return;
  const ctx = canvas.getContext("2d");

  let tick = 0;
  function renderPulse() {
    tick += 1;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#130e1c";
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    const x = 36 + ((tick * 12) % Math.max(40, canvas.width - 140));
    const y = 64 + Math.sin(tick * 0.25) * 24;
    ctx.strokeStyle = "#ff8fab";
    ctx.lineWidth = 2;
    ctx.strokeRect(x - 10, y - 22, 110, 34);
    ctx.fillStyle = "#bde0fe";
    ctx.font = "14px monospace";
    ctx.fillText(`v1rtu4lyz1um #${tick}`, x, y);
  }

  setInterval(renderPulse, 180);
  renderPulse();

  window.v1rtu4lyz1umProbe = async function (pathExpr = "$.nodes.*") {
    try {
      const res = await fetch(`/api/jsonpath/local_workspace?path=${encodeURIComponent(pathExpr)}`);
      const data = await res.json();
      out.textContent = JSON.stringify(data, null, 2);
    } catch (err) {
      out.textContent = `JSONPath-Check offline/lokal: ${err.message}`;
    }
  };
})();
"""

PAGE_CSS = """
* { box-sizing: border-box; }
body {
  margin: 0;
  min-height: 100vh;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  background: radial-gradient(circle at top, #2a1f3d 0%, #181322 72%);
  color: #fff0f5;
  padding: 24px;
}
.shell {
  max-width: 820px;
  margin: 0 auto;
  background: #221a30;
  border: 2px solid #ff8fab;
  border-radius: 18px;
  padding: 20px;
  display: grid;
  gap: 14px;
}
.row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
button {
  border: 1px solid #bde0fe;
  background: #161020;
  color: #fff0f5;
  padding: 8px 14px;
  border-radius: 10px;
  font-family: inherit;
  cursor: pointer;
}
button.primary { background: #ff8fab; color: #181322; border-color: #ff8fab; font-weight: bold; }
canvas {
  width: 100%;
  max-height: 140px;
  border-radius: 12px;
  border: 1px solid #3c2d54;
  display: block;
}
pre {
  margin: 0;
  background: #130e1c;
  border: 1px solid #332648;
  border-radius: 12px;
  padding: 12px;
  color: #bde0fe;
  font-size: 12px;
  overflow-x: auto;
}
"""


@component
def IndexHtml5App():
    active_tab, set_active_tab = use_state("dom2orm")
    jsonpath_expr, set_jsonpath_expr = use_state("$.nodes.*")

    return html.html(
        {"lang": "de"},
        html.head(
            html.meta({"charset": "utf-8"}),
            html.meta({"name": "viewport", "content": "width=device-width, initial-scale=1.0"}),
            html.title({}, "v1rtu4lyz1um.com · HTML5 + ReactPy + JS"),
            html.style({}, PAGE_CSS),
        ),
        html.body(
            html.main(
                {"class_name": "shell"},
                html.div(
                    {"class_name": "row"},
                    html.h1({"style": {"margin": 0, "fontSize": "20px", "color": "#ff8fab"}}, "v1rtu4lyz1um.com · index.html"),
                    html.span({"style": {"fontSize": "12px", "color": "#bde0fe"}}, f"dir: {BASE_DIR.name}"),
                ),
                html.div(
                    {"class_name": "row"},
                    html.button(
                        {"class_name": "primary" if active_tab == "dom2orm" else "", "onClick": lambda _e: set_active_tab("dom2orm")},
                        "DOM2ORM + JSONPath",
                    ),
                    html.button(
                        {"class_name": "primary" if active_tab == "files" else "", "onClick": lambda _e: set_active_tab("files")},
                        "Local File Server",
                    ),
                    html.button(
                        {"class_name": "primary" if active_tab == "notebooks" else "", "onClick": lambda _e: set_active_tab("notebooks")},
                        "NotebookDom",
                    ),
                    html.button(
                        {
                            "onClick": lambda _e: set_jsonpath_expr("$.nodes.*" if jsonpath_expr == "$" else "$"),
                        },
                        f"Pfad: {jsonpath_expr}",
                    ),
                ),
                html.canvas({"id": "v1rtu4lyz1um-canvas", "width": "640", "height": "130"}),
                html.div(
                    {"style": {"fontSize": "13px", "color": "#fff0f5"}},
                    f"Aktiver Modus: {active_tab} · JSONPath-Ausdruck: {jsonpath_expr}",
                ),
                html.pre({"id": "js-bridge-output"}, "Warte auf JS-Probe (/api/jsonpath/local_workspace) oder Klick..."),
                html.script({}, CLIENT_JS),
            )
        ),
    )


if __name__ == "__main__":
    run(IndexHtml5App)
