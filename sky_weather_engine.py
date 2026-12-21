"""Lightweight Live Sky, Planet, Weather & Season Canvas Engine + 3D RGB Marquee.

Pre-allocates all canvas primitives once and updates coordinates in-place so
RAM usage stays flat with zero object churn.
"""

from __future__ import annotations

import math
import random
import tkinter as tk
from datetime import datetime

import customtkinter as ctk


def _season_for_month(month: int) -> str:
    if month in (12, 1, 2):
        return "winter"
    if month in (3, 4, 5):
        return "spring"
    if month in (6, 7, 8):
        return "monsoon"
    return "autumn"


def _time_phase(hour: int) -> str:
    if 5 <= hour <= 10:
        return "morning"
    if 11 <= hour <= 15:
        return "day"
    if 16 <= hour <= 18:
        return "evening"
    return "night"


class LiveSkyWeatherCanvas(tk.Canvas):
    """Low-overhead 2D sky, glowing planet, stars, weather, and season background."""

    def __init__(self, master, **kwargs) -> None:
        super().__init__(master, highlightthickness=0, bd=0, **kwargs)
        self._canvas_w = 1240
        self._canvas_h = 800
        self._tick = 0
        self._lightning_frames = 0
        self._weather_mode = "auto"
        self._seasonal_enabled = True
        self._last_bg: str | None = None
        self._item_vis: dict[int, bool] = {}
        self._item_fill: dict[int, str] = {}

        # Pre-allocated item pools (fixed memory footprint)
        self._stars: list[tuple[int, float, float, float, float]] = []
        self._planet_glow_ids: list[int] = []
        self._planet_core_id: int = 0
        self._planet_land_ids: list[int] = []
        self._sun_id: int = 0
        self._sun_glow_id: int = 0
        self._clouds: list[tuple[list[int], float, float, float]] = []
        self._birds: list[tuple[int, float, float, float, float]] = []
        self._fiber_rays: list[tuple[int, int, float, float, float, str, str]] = []
        self._center_glow_ids: list[int] = []

        self._init_scene_items()
        self.bind("<Configure>", self._on_resize)
        self.after(80, self._animate)

    def _init_scene_items(self) -> None:
        # Dark Neon Fiber-Optic Burst: 48 pre-allocated radiating rays + tip dots (ultra-low CPU)
        for i in range(48):
            angle = (i / 48.0) * math.pi * 2.0 + random.uniform(-0.025, 0.025)
            length_ratio = random.uniform(0.32, 0.96)
            phase = random.uniform(0, math.pi * 2.0)
            deg = (math.degrees(angle) % 360.0)
            if 170.0 <= deg < 265.0:
                ray_col, dot_col = random.choice((("#FF2A5F", "#FF85A1"), ("#FF4D79", "#FFB3C6")))
            elif 265.0 <= deg or deg < 10.0:
                ray_col, dot_col = random.choice((("#4ADE80", "#BBF7D0"), ("#84CC16", "#ECFCCB")))
            else:
                ray_col, dot_col = random.choice((("#A855F7", "#E9D5FF"), ("#6366F1", "#C7D2FE"), ("#38BDF8", "#BAE6FD")))
            lid = self.create_line(0, 0, 0, 0, fill=ray_col, width=1.15)
            did = self.create_oval(0, 0, 3, 3, fill=dot_col, outline="")
            self._fiber_rays.append((lid, did, angle, length_ratio, phase, ray_col, dot_col))

        # Bright white/magenta center glow
        for r, col in ((46, "#4A1259"), (28, "#FF4FD8"), (14, "#FFFFFF")):
            gid = self.create_oval(0, 0, r * 2, r * 2, fill=col, outline="")
            self._center_glow_ids.append(gid)

    def _on_resize(self, event: tk.Event) -> None:
        if event.width > 100 and event.height > 100:
            self._canvas_w = event.width
            self._canvas_h = event.height

    def _set_visible(self, item_id: int, visible: bool) -> None:
        if self._item_vis.get(item_id) != visible:
            self._item_vis[item_id] = visible
            self.itemconfigure(item_id, state="normal" if visible else "hidden")

    def _set_fill(self, item_id: int, color: str) -> None:
        if self._item_fill.get(item_id) != color:
            self._item_fill[item_id] = color
            self.itemconfigure(item_id, fill=color)

    def set_seasonal_enabled(self, enabled: bool) -> None:
        self._seasonal_enabled = bool(enabled)
        if not self._seasonal_enabled:
            for item_id in list(self._item_vis.keys()):
                self._set_visible(item_id, False)

    def _animate(self) -> None:
        self._tick += 1
        w, h = self._canvas_w, self._canvas_h
        if self._last_bg != "#020206":
            self._last_bg = "#020206"
            self.configure(bg="#020206")

        if self._seasonal_enabled:
            cx, cy = w * 0.50, h * 0.46
            max_r = math.hypot(w, h) * 0.56
            t = self._tick * 0.08
            for lid, did, angle, length_ratio, phase, ray_col, dot_col in self._fiber_rays:
                pulse = 1.0 + 0.04 * math.sin(t + phase)
                r = max_r * length_ratio * pulse
                ex = cx + math.cos(angle) * r
                ey = cy + math.sin(angle) * r
                self._set_visible(lid, True)
                self._set_visible(did, True)
                self.coords(lid, cx, cy, ex, ey)
                self.coords(did, ex - 1.8, ey - 1.8, ex + 1.8, ey + 1.8)
            for idx, gid in enumerate(self._center_glow_ids):
                rad = (46, 28, 14)[idx] * (1.0 + 0.06 * math.sin(t * 1.3 + idx))
                self._set_visible(gid, True)
                self.coords(gid, cx - rad, cy - rad, cx + rad, cy + rad)

        self.after(180, self._animate)


class MarqueeBanner3D(ctk.CTkFrame):
    """Smooth continuous 3D RGB + Teal sliding marquee banner."""

    RGB_COLORS = (
        "#4FD1C5",
        "#38BDF8",
        "#A78BFA",
        "#F472B6",
        "#34D399",
        "#20B2AA",
    )

    def __init__(
        self,
        master,
        text: str = "✦  QBrain Facebook  Web Create  ✦  Independent Chrome Engine  ✦  Auto OTP & Cookie Saver  ✦",
        **kwargs,
    ) -> None:
        super().__init__(master, height=28, fg_color="#0A1424", corner_radius=8, border_width=1, border_color="#008080", **kwargs)
        self.pack_propagate(False)
        self._text = text
        self._canvas = tk.Canvas(self, height=26, bg="#0A1424", highlightthickness=0, bd=0)
        self._canvas.pack(fill="both", expand=True, padx=4, pady=1)

        self._shadow_id = self._canvas.create_text(
            520, 14, text=self._text, fill="#004D4D", font=("Segoe UI", 10, "bold"), anchor="w"
        )
        self._main_id = self._canvas.create_text(
            518, 13, text=self._text, fill="#4FD1C5", font=("Segoe UI", 10, "bold"), anchor="w"
        )
        self._x = 520.0
        self._step = 0
        self._text_w = 0
        self._last_col = ""
        self.after(60, self._tick)

    def _tick(self) -> None:
        w = max(200, self._canvas.winfo_width())
        self._x -= 2.2
        if self._text_w <= 0:
            bbox = self._canvas.bbox(self._main_id)
            self._text_w = (bbox[2] - bbox[0]) if bbox else 460
        if self._x + self._text_w < 0:
            self._x = float(w + 20)

        self._step += 1
        col = self.RGB_COLORS[(self._step // 14) % len(self.RGB_COLORS)]
        if col != self._last_col:
            self._last_col = col
            self._canvas.itemconfigure(self._main_id, fill=col)
        self._canvas.coords(self._shadow_id, self._x + 2, 14)
        self._canvas.coords(self._main_id, self._x, 13)
        self.after(50, self._tick)
