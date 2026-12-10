from __future__ import annotations

import asyncio
import base64
import io
import os
from pathlib import Path
from typing import Any

from pyboy import PyBoy
from pyboy.utils import WindowEvent
from reactpy import component, html, run, use_effect, use_state

ROM_PATH = os.environ.get("PYBOY_ROM_PATH", "game.gb")


class PyBoySession:
    """Kapselt eine Headless-PyBoy-Instanz für Ticks, Inputs und Frame-Export."""

    def __init__(self, rom_path: str) -> None:
        self.rom_path = rom_path
        self.frame_count = 0
        self.pyboy: PyBoy | None = None
        if Path(rom_path).exists():
            self.pyboy = PyBoy(rom_path, window="null")

    @property
    def active(self) -> bool:
        return self.pyboy is not None

    def tick(self, frames: int = 1) -> None:
        if not self.pyboy:
            return
        for _ in range(max(1, frames)):
            self.pyboy.tick()
            self.frame_count += 1

    def press_button(self, button: str) -> None:
        if not self.pyboy:
            return
        mapping = {
            "up": (WindowEvent.PRESS_ARROW_UP, WindowEvent.RELEASE_ARROW_UP),
            "down": (WindowEvent.PRESS_ARROW_DOWN, WindowEvent.RELEASE_ARROW_DOWN),
            "left": (WindowEvent.PRESS_ARROW_LEFT, WindowEvent.RELEASE_ARROW_LEFT),
            "right": (WindowEvent.PRESS_ARROW_RIGHT, WindowEvent.RELEASE_ARROW_RIGHT),
            "a": (WindowEvent.PRESS_BUTTON_A, WindowEvent.RELEASE_BUTTON_A),
            "b": (WindowEvent.PRESS_BUTTON_B, WindowEvent.RELEASE_BUTTON_B),
            "start": (WindowEvent.PRESS_BUTTON_START, WindowEvent.RELEASE_BUTTON_START),
            "select": (WindowEvent.PRESS_BUTTON_SELECT, WindowEvent.RELEASE_BUTTON_SELECT),
        }
        press_ev, release_ev = mapping[button]
        self.pyboy.send_input(press_ev)
        self.pyboy.tick()
        self.pyboy.send_input(release_ev)
        self.pyboy.tick()
        self.frame_count += 2

    def screen_data_uri(self) -> str:
        """Liefert den aktuellen Game-Boy-Screen als PNG-Data-URI oder Platzhalter-SVG."""
        if not self.pyboy:
            svg = (
                f"<svg xmlns='http://www.w3.org/2000/svg' width='320' height='288'>"
                f"<rect width='100%' height='100%' fill='#161321'/>"
                f"<text x='16' y='136' fill='#ff8fab' font-family='monospace' font-size='14'>"
                f"Keine ROM gefunden: {self.rom_path}</text>"
                f"<text x='16' y='162' fill='#bde0fe' font-family='monospace' font-size='12'>"
                f"Setze PYBOY_ROM_PATH=/pfad/zu/rom.gb</text></svg>"
            )
            encoded_svg = base64.b64encode(svg.encode("utf-8")).decode("ascii")
            return f"data:image/svg+xml;base64,{encoded_svg}"

        pil_img = self.pyboy.screen.image
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        b64_png = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/png;base64,{b64_png}"

    def close(self) -> None:
        if self.pyboy is not None:
            self.pyboy.stop(save=False)
            self.pyboy = None


SESSION = PyBoySession(ROM_PATH)


@component
def DPadAndButtons(on_action: Any) -> Any:
    btn_style = {
        "padding": "10px 14px",
        "borderRadius": "10px",
        "border": "1px solid #bde0fe",
        "backgroundColor": "#221a30",
        "color": "#fff0f5",
        "fontFamily": "monospace",
        "cursor": "pointer",
    }
    return html.div(
        {"style": {"display": "grid", "gap": "12px", "marginTop": "12px"}},
        html.div(
            {"style": {"display": "flex", "gap": "8px", "justifyContent": "center"}},
            html.button({"style": btn_style, "onClick": lambda _e: on_action("up")}, "↑"),
            html.button({"style": btn_style, "onClick": lambda _e: on_action("down")}, "↓"),
            html.button({"style": btn_style, "onClick": lambda _e: on_action("left")}, "←"),
            html.button({"style": btn_style, "onClick": lambda _e: on_action("right")}, "→"),
        ),
        html.div(
            {"style": {"display": "flex", "gap": "8px", "justifyContent": "center", "flexWrap": "wrap"}},
            html.button({"style": btn_style, "onClick": lambda _e: on_action("b")}, "B"),
            html.button({"style": btn_style, "onClick": lambda _e: on_action("a")}, "A"),
            html.button({"style": btn_style, "onClick": lambda _e: on_action("select")}, "SELECT"),
            html.button({"style": btn_style, "onClick": lambda _e: on_action("start")}, "START"),
        ),
    )


@component
def PyBoyFrontend() -> Any:
    tick_counter, set_tick_counter = use_state(0)
    running, set_running = use_state(SESSION.active)

    def handle_step(n: int = 1) -> None:
        SESSION.tick(n)
        set_tick_counter(SESSION.frame_count)

    def handle_button(btn: str) -> None:
        SESSION.press_button(btn)
        set_tick_counter(SESSION.frame_count)

    async def _loop() -> None:
        while running:
            await asyncio.sleep(0.08)
            SESSION.tick(4)
            set_tick_counter(SESSION.frame_count)

    use_effect(_loop, [running])

    return html.main(
        {
            "style": {
                "maxWidth": "520px",
                "margin": "32px auto",
                "padding": "20px",
                "borderRadius": "18px",
                "backgroundColor": "#181322",
                "color": "#fff0f5",
                "fontFamily": "monospace",
            }
        },
        html.h2({"style": {"marginTop": 0, "color": "#ff8fab"}}, "PyBoy · ReactPy Frontend"),
        html.div(
            {"style": {"fontSize": "12px", "color": "#bde0fe", "marginBottom": "12px"}},
            f"ROM: {ROM_PATH} | Frames: {tick_counter} | Engine: {'aktiv' if SESSION.active else 'Platzhalter'}",
        ),
        html.img(
            {
                "src": SESSION.screen_data_uri(),
                "alt": "PyBoy Display",
                "style": {
                    "width": "100%",
                    "maxHeight": "360px",
                    "objectFit": "contain",
                    "imageRendering": "pixelated",
                    "borderRadius": "12px",
                    "border": "2px solid #ff8fab",
                    "backgroundColor": "#130e1c",
                },
            }
        ),
        html.div(
            {"style": {"display": "flex", "gap": "8px", "justifyContent": "center", "marginTop": "12px"}},
            html.button(
                {
                    "style": {
                        "padding": "10px 16px",
                        "borderRadius": "10px",
                        "border": "none",
                        "backgroundColor": "#ff8fab",
                        "color": "#181322",
                        "fontWeight": "bold",
                        "cursor": "pointer",
                    },
                    "onClick": lambda _e: set_running(not running),
                },
                "Pause" if running else "Auto-Tick",
            ),
            html.button(
                {
                    "style": {
                        "padding": "10px 14px",
                        "borderRadius": "10px",
                        "border": "1px solid #bde0fe",
                        "backgroundColor": "#221a30",
                        "color": "#fff0f5",
                        "cursor": "pointer",
                    },
                    "onClick": lambda _e: handle_step(1),
                },
                "+1 Frame",
            ),
            html.button(
                {
                    "style": {
                        "padding": "10px 14px",
                        "borderRadius": "10px",
                        "border": "1px solid #bde0fe",
                        "backgroundColor": "#221a30",
                        "color": "#fff0f5",
                        "cursor": "pointer",
                    },
                    "onClick": lambda _e: handle_step(30),
                },
                "+30 Frames",
            ),
        ),
        DPadAndButtons(handle_button),
    )


if __name__ == "__main__":
    try:
        run(PyBoyFrontend)
    finally:
        SESSION.close()
