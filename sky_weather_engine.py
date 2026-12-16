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
        self._rain: list[tuple[int, float, float, float, float]] = []
        self._season_items: list[tuple[int, float, float, float, float]] = []

        self._init_scene_items()
        self.bind("<Configure>", self._on_resize)
        self.after(80, self._animate)

    def _init_scene_items(self) -> None:
        # 42 twinkling stars
        for _ in range(42):
            rx = random.random()
            ry = random.uniform(0.02, 0.55)
            sz = random.choice((1.5, 2.0, 2.5))
            phase = random.uniform(0, math.pi * 2)
            sid = self.create_oval(0, 0, sz, sz, fill="#E2E8F0", outline="")
            self._stars.append((sid, rx, ry, sz, phase))

        # Glowing planet / world (upper-right sky)
        for r, col in ((64, "#0B3B45"), (52, "#0E4F5C"), (42, "#136878")):
            gid = self.create_oval(0, 0, r * 2, r * 2, fill=col, outline="")
            self._planet_glow_ids.append(gid)
        self._planet_core_id = self.create_oval(0, 0, 68, 68, fill="#008080", outline="#4FD1C5", width=1)
        for _ in range(4):
            lid = self.create_oval(0, 0, 14, 9, fill="#20B2AA", outline="")
            self._planet_land_ids.append(lid)

        # Sun + soft halo
        self._sun_glow_id = self.create_oval(0, 0, 76, 76, fill="#F59E0B", outline="")
        self._sun_id = self.create_oval(0, 0, 44, 44, fill="#FDE047", outline="")

        # 5 drifting clouds (3 ovals each)
        for i in range(5):
            parts = [
                self.create_oval(0, 0, 52, 26, fill="#334155", outline=""),
                self.create_oval(0, 0, 44, 24, fill="#334155", outline=""),
                self.create_oval(0, 0, 40, 20, fill="#334155", outline=""),
            ]
            self._clouds.append((parts, i * 0.22, random.uniform(0.06, 0.28), random.uniform(0.35, 0.75)))

        # 6 flying birds (morning & evening)
        for i in range(6):
            bid = self.create_line(0, 0, 6, -3, 12, 0, fill="#94A3B8", width=1.6, smooth=True)
            self._birds.append((bid, random.uniform(0, 1), random.uniform(0.10, 0.34), random.uniform(1.2, 2.1), i * 0.9))

        # 36 raindrops
        for _ in range(36):
            rid = self.create_line(0, 0, -2, 10, fill="#38BDF8", width=1.2)
            self._rain.append((rid, random.random(), random.random(), random.uniform(7.0, 11.5), random.uniform(1.0, 2.0)))

        # 18 season particles (winter fog / spring petals / autumn kashful)
        for _ in range(18):
            pid = self.create_oval(0, 0, 6, 6, fill="#F472B6", outline="")
            self._season_items.append((pid, random.random(), random.random(), random.uniform(0.6, 1.4), random.uniform(0, 6.28)))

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

    def _animate(self) -> None:
        self._tick += 1
        now = datetime.now()
        phase = _time_phase(now.hour)
        season = _season_for_month(now.month)
        w, h = self._canvas_w, self._canvas_h

        # Lightning flash during monsoon / rain
        is_rain = season == "monsoon" or (self._tick % 900 > 650)
        if is_rain and self._lightning_frames == 0 and random.random() < 0.008:
            self._lightning_frames = 3

        if self._lightning_frames > 0:
            bg = "#334155" if self._lightning_frames % 2 == 1 else "#1E293B"
            self._lightning_frames -= 1
        else:
            bg = {
                "night": "#070D19",
                "morning": "#13213A",
                "day": "#0F1E33",
                "evening": "#1E1B2E",
            }[phase]
        if bg != self._last_bg:
            self._last_bg = bg
            self.configure(bg=bg)

        # Stars (night & dawn)
        show_stars = phase in ("night", "morning")
        for sid, rx, ry, sz, ph in self._stars:
            self._set_visible(sid, show_stars)
            if show_stars:
                x = rx * w
                y = ry * h
                self.coords(sid, x, y, x + sz, y + sz)
                bright = 0.5 + 0.5 * math.sin(self._tick * 0.09 + ph)
                col = "#F8FAFC" if bright > 0.72 else ("#94A3B8" if bright > 0.35 else "#334155")
                self._set_fill(sid, col)

        # Glowing Planet / World
        px = w * 0.86
        py = h * 0.16
        pulse = 1.0 + 0.04 * math.sin(self._tick * 0.05)
        for idx, gid in enumerate(self._planet_glow_ids):
            r = (62 - idx * 11) * pulse
            self.coords(gid, px - r, py - r, px + r, py + r)
            self._set_visible(gid, phase in ("night", "evening"))
        self.coords(self._planet_core_id, px - 30, py - 30, px + 30, py + 30)
        self._set_visible(self._planet_core_id, phase in ("night", "evening"))
        offsets = [(-12, -8, 16, 10), (4, -14, 14, 8), (-6, 8, 18, 9), (8, 4, 12, 8)]
        for lid, (ox, oy, lw, lh) in zip(self._planet_land_ids, offsets):
            self._set_visible(lid, phase in ("night", "evening"))
            drift = math.sin(self._tick * 0.02) * 3
            self.coords(lid, px + ox + drift, py + oy, px + ox + lw + drift, py + oy + lh)

        # Sun (morning, day, evening)
        show_sun = phase in ("morning", "day", "evening")
        self._set_visible(self._sun_id, show_sun)
        self._set_visible(self._sun_glow_id, show_sun)
        if show_sun:
            sx = w * (0.20 if phase == "morning" else (0.50 if phase == "day" else 0.78))
            sy = h * (0.20 if phase == "morning" else (0.11 if phase == "day" else 0.24))
            sun_col = "#FDE047" if phase != "evening" else "#FB923C"
            halo_col = "#78350F" if phase == "evening" else "#422006"
            self._set_fill(self._sun_id, sun_col)
            self._set_fill(self._sun_glow_id, halo_col)
            self.coords(self._sun_glow_id, sx - 36 * pulse, sy - 36 * pulse, sx + 36 * pulse, sy + 36 * pulse)
            self.coords(self._sun_id, sx - 20, sy - 20, sx + 20, sy + 20)

        # Clouds
        cloud_col = "#1E293B" if phase == "night" else ("#334155" if is_rain else "#1E3A5F")
        new_clouds = []
        for parts, rx, ry, spd in self._clouds:
            rx = (rx + spd / max(400, w)) % 1.15
            cx = (rx - 0.08) * w
            cy = ry * h
            self.coords(parts[0], cx, cy, cx + 64, cy + 28)
            self.coords(parts[1], cx + 22, cy - 10, cx + 78, cy + 22)
            self.coords(parts[2], cx + 44, cy + 2, cx + 96, cy + 26)
            for p_id in parts:
                self._set_fill(p_id, cloud_col)
            new_clouds.append((parts, rx, ry, spd))
        self._clouds = new_clouds

        # Flying birds (morning & evening)
        show_birds = phase in ("morning", "evening") and not is_rain
        new_birds = []
        for bid, rx, ry, spd, ph in self._birds:
            self._set_visible(bid, show_birds)
            if show_birds:
                rx = (rx + spd / max(400, w)) % 1.05
                bx = rx * w
                by = ry * h + math.sin(self._tick * 0.12 + ph) * 6
                wing = math.sin(self._tick * 0.35 + ph) * 4
                self.coords(bid, bx - 7, by + wing, bx, by - 3, bx + 7, by + wing)
            new_birds.append((bid, rx, ry, spd, ph))
        self._birds = new_birds

        # Raindrops
        new_rain = []
        for rid, rx, ry, vy, vx in self._rain:
            self._set_visible(rid, is_rain)
            if is_rain:
                ry = (ry + vy / max(300, h)) % 1.0
                rx = (rx - vx / max(500, w)) % 1.0
                x = rx * w
                y = ry * h
                self.coords(rid, x, y, x - 2, y + 11)
            new_rain.append((rid, rx, ry, vy, vx))
        self._rain = new_rain

        # Season particles (winter fog, spring blossoms, autumn kashful)
        show_season = not is_rain and season in ("winter", "spring", "autumn")
        new_season = []
        for pid, rx, ry, spd, ph in self._season_items:
            self._set_visible(pid, show_season)
            if show_season:
                if season == "winter":
                    rx = (rx + 0.0008 * spd) % 1.05
                    x, y = rx * w, (0.65 + (ry * 0.3)) * h
                    self._set_fill(pid, "#475569")
                    self.coords(pid, x, y, x + 28, y + 7)
                elif season == "spring":
                    ry = (ry + 0.0018 * spd) % 1.0
                    rx = (rx + 0.0009 * math.sin(self._tick * 0.05 + ph)) % 1.0
                    x, y = rx * w, ry * h
                    self._set_fill(pid, "#F472B6")
                    self.coords(pid, x, y, x + 6, y + 6)
                else:  # autumn kashful
                    rx = (rx + 0.0014 * spd) % 1.05
                    ry = (ry + 0.0005 * math.sin(self._tick * 0.06 + ph)) % 1.0
                    x, y = rx * w, ry * h
                    self._set_fill(pid, "#E2E8F0")
                    self.coords(pid, x, y, x + 7, y + 4)
            new_season.append((pid, rx, ry, spd, ph))
        self._season_items = new_season

        self.after(120, self._animate)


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
