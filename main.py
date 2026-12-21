"""FB Web Create - QBrain SMS-style Facebook Account Creation Browser Automation."""

from __future__ import annotations

import csv
import io
import os
import queue
import re
import subprocess
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import customtkinter as ctk
from PIL import Image
from selenium import webdriver

from fb_create_engine import (
    FBCreateBrowserEngine,
    LANGUAGE_OPTIONS,
    REG_ENDPOINTS,
    detect_geo_locale_from_number,
    parse_numbers,
    resolve_accept_language,
)
from sky_weather_engine import LiveSkyWeatherCanvas, MarqueeBanner3D
from updater import (
    check_for_update,
    download_and_apply_update,
    get_local_version,
    restart_application,
)

BASE_DIR = Path(__file__).resolve().parent
SAVED_NUMBERS_FILE = BASE_DIR / "saved_numbers.txt"
CONFIRM_NUMBERS_FILE = BASE_DIR / "confirm_number.txt"
UID_PASS_COOKIE_FILE = BASE_DIR / "uid_pass_cookie.txt"

PALETTES: dict[str, dict[str, str]] = {
    "dark": {
        "bg": "#020206",
        "card": "transparent",
        "card_alt": "transparent",
        "border": "#008080",
        "text": "#F8FAFC",
        "muted": "#4FD1C5",
        "accent": "#008080",
        "accent_hover": "#20B2AA",
        "accent_deep": "#006666",
    },
    "light": {
        "bg": "#F1F5F9",
        "card": "#FFFFFF",
        "card_alt": "#E2E8F0",
        "border": "#008080",
        "text": "#0F172A",
        "muted": "#006666",
        "accent": "#008080",
        "accent_hover": "#20B2AA",
        "accent_deep": "#006666",
    },
}


def format_duration(seconds: float) -> str:
    secs = max(0, int(seconds))
    mins, s = divmod(secs, 60)
    hrs, m = divmod(mins, 60)
    return f"{hrs:02d}:{m:02d}:{s:02d}"


class StatCard(ctk.CTkFrame):
    """KPI summary card matching QBrain SMS styling."""

    def __init__(self, master, title: str, accent_color: str, **kwargs) -> None:
        super().__init__(master, corner_radius=12, border_width=1, **kwargs)
        self.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            self,
            text=title,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=(PALETTES["light"]["muted"], PALETTES["dark"]["muted"]),
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 2))
        self.value_lbl = ctk.CTkLabel(
            self,
            text="0",
            font=ctk.CTkFont(family="Consolas", size=22, weight="bold"),
            text_color=accent_color,
        )
        self.value_lbl.grid(row=1, column=0, sticky="w", padx=14, pady=(0, 10))

    def set_value(self, value: str | int) -> None:
        self.value_lbl.configure(text=str(value))


class FBWebCreateApp:
    """Main GUI application for Facebook Web Create browser automation."""

    def __init__(self, root: ctk.CTk) -> None:
        self.root = root
        self.root.title("QBrain Facebook  Web Create")
        sw = max(1024, self.root.winfo_screenwidth())
        sh = max(720, self.root.winfo_screenheight())
        app_w = min(1180, sw - 40)
        app_h = min(740, max(520, sh - 80))
        app_y = max(20, (sh - app_h) // 2)
        app_x = max(0, (sw - app_w) // 2)
        self.root.geometry(f"{app_w}x{app_h}+{app_x}+{app_y}")
        self.root.minsize(960, 400)

        self.engine = FBCreateBrowserEngine()
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.running = False
        self.start_ts = 0.0

        self.proxies: list[str] = []
        self._proxy_idx = 0
        self.active_drivers: list[webdriver.Chrome] = []
        self._active_procs: list[subprocess.Popen] = []
        self._container_win: ctk.CTkToplevel | None = None
        self._container_slots: dict[int, tk.Frame] = {}
        self._embedded_hwnds: set[int] = set()
        self.results: list[tuple[int, str, str, str, str]] = []
        self.cookie_results: list[tuple[str, str, str]] = []
        self.device_cards: dict[int, dict] = {}
        self.pending_tree_rows: list[tuple[int, str, str, str, str]] = []
        self._otp_wait_queue: queue.Queue[tuple[str, threading.Event, list[str]]] = queue.Queue()
        self._current_otp_req: tuple[str, threading.Event, list[str]] | None = None
        self._otp_ui_lock = threading.Lock()

        self.total_targets = 0
        self.processed_count = 0
        self.otp_sent_count = 0
        self.blocked_count = 0
        self.error_count = 0

        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.on_exit)

    def _toggle_seasonal_touches(self) -> None:
        self._seasonal_enabled = not self._seasonal_enabled
        if hasattr(self, "sky_canvas"):
            self.sky_canvas.set_seasonal_enabled(self._seasonal_enabled)
        if hasattr(self, "seasonal_btn"):
            self.seasonal_btn.configure(
                text="Hide Seasonal Touches" if self._seasonal_enabled else "Show Seasonal Touches"
            )

    def _tick_devices_clock(self) -> None:
        """Update live date & time on the Devices tab without extra memory overhead."""
        try:
            if hasattr(self, "devices_clock_lbl") and self.devices_clock_lbl.winfo_exists():
                self.devices_clock_lbl.configure(
                    text=datetime.now().strftime("%Y-%m-%d  |  %I:%M:%S %p")
                )
            self.root.after(1000, self._tick_devices_clock)
        except Exception:
            pass

    def _palette(self) -> dict[str, str]:
        mode = ctk.get_appearance_mode().lower()
        return PALETTES["dark" if mode == "dark" else "light"]

    def _build_ui(self) -> None:
        p = self._palette()
        self.root.configure(fg_color=(PALETTES["light"]["bg"], PALETTES["dark"]["bg"]))
        self.root.grid_columnconfigure(0, weight=1)
        self.root.grid_rowconfigure(3, weight=1)

        # Lightweight live sky, planet, weather & season background
        self.sky_canvas = LiveSkyWeatherCanvas(self.root)
        self.sky_canvas.place(x=0, y=0, relwidth=1, relheight=1)

        self._glow_step = 0
        self._build_header(p)
        self._build_kpi_row(p)
        self._build_progress_bar(p)
        self._build_main_workspace(p)
        self._build_action_bar(p)
        self._apply_treeview_style()
        self._update_clock()
        self._pulse_teal_glow()
        self.root.after(1500, lambda: self._check_update_async(silent=True))

    def _apply_3d_btn(
        self,
        btn: ctk.CTkButton,
        base_fg: str = "#008080",
        hover_fg: str = "#20B2AA",
        active_fg: str = "#006666",
    ) -> None:
        """Apply 3D border lighting, hover elevation glow, and click press feedback."""
        btn.configure(
            border_width=1,
            border_color="#4FD1C5",
            fg_color=base_fg,
            hover_color=hover_fg,
            text_color="#FFFFFF",
        )
        btn.bind("<Enter>", lambda _e: btn.configure(border_width=2, border_color="#99F6E4"))
        btn.bind("<Leave>", lambda _e: btn.configure(border_width=1, border_color="#4FD1C5", fg_color=base_fg))
        btn.bind("<ButtonPress-1>", lambda _e: btn.configure(fg_color=active_fg, border_color="#006666"))
        btn.bind("<ButtonRelease-1>", lambda _e: btn.configure(fg_color=hover_fg, border_color="#99F6E4"))

    def _pulse_teal_glow(self) -> None:
        """Subtle breathing teal neon glow on active header card."""
        glow_cycle = ("#0D5C5C", "#008080", "#149B9B", "#20B2AA", "#149B9B", "#008080")
        col = glow_cycle[self._glow_step % len(glow_cycle)]
        self._glow_step += 1
        try:
            self.header_card.configure(border_color=col)
        except Exception:
            pass
        self.root.after(700, self._pulse_teal_glow)

    def _build_header(self, p: dict[str, str]) -> None:
        self.header_card = ctk.CTkFrame(
            self.root,
            corner_radius=12,
            border_width=2,
            fg_color="transparent",
            border_color="#008080",
        )
        self.header_card.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
        self.header_card.grid_columnconfigure(1, weight=1)

        title_box = ctk.CTkFrame(self.header_card, fg_color="transparent")
        title_box.grid(row=0, column=0, sticky="w", padx=16, pady=10)
        ctk.CTkLabel(
            title_box,
            text="QBrain Facebook  Web Create",
            font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"),
            text_color=("#008080", "#4FD1C5"),
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_box,
            text="Facebook Account Creation Browser Automation (facebook.com/reg/?_rdr)",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color=(PALETTES["light"]["muted"], "#38B2AC"),
        ).pack(anchor="w")

        self.marquee = MarqueeBanner3D(self.header_card)
        self.marquee.grid(row=0, column=1, sticky="ew", padx=14, pady=10)

        right_hdr = ctk.CTkFrame(self.header_card, fg_color="transparent")
        right_hdr.grid(row=0, column=2, sticky="e", padx=16, pady=10)

        self._seasonal_enabled = True
        self.seasonal_btn = ctk.CTkButton(
            right_hdr,
            text="Hide Seasonal Touches",
            width=155,
            height=26,
            corner_radius=13,
            fg_color=("#E2E8F0", "#111827"),
            hover_color=("#CBD5E1", "#1E293B"),
            border_width=1,
            border_color=("#94A3B8", "#38B2AC"),
            text_color=("#0F172A", "#DBEAFE"),
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            command=self._toggle_seasonal_touches,
        )
        self.seasonal_btn.pack(side="left", padx=(0, 10))

        self.clock_lbl = ctk.CTkLabel(
            right_hdr,
            text="",
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color=(PALETTES["light"]["muted"], "#4FD1C5"),
        )
        self.clock_lbl.pack(side="left", padx=(0, 10))

        self.update_btn = ctk.CTkButton(
            right_hdr,
            text=f"v{get_local_version()} ↻",
            width=82,
            height=28,
            fg_color="#0F766E",
            hover_color="#14B8A6",
            text_color="#FFFFFF",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            command=lambda: self._check_update_async(silent=False),
        )
        self.update_btn.pack(side="left", padx=(0, 10))

        self.theme_menu = ctk.CTkOptionMenu(
            right_hdr,
            values=["Dark", "Light"],
            width=100,
            height=28,
            fg_color="#008080",
            button_color="#006666",
            button_hover_color="#20B2AA",
            command=self._on_theme_change,
        )
        self.theme_menu.set("Dark")
        self.theme_menu.pack(side="left")

    def _build_kpi_row(self, p: dict[str, str]) -> None:
        row = ctk.CTkFrame(self.root, fg_color="transparent")
        row.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))
        for i in range(5):
            row.grid_columnconfigure(i, weight=1, uniform="kpi")

        card_kw = {
            "fg_color": "transparent",
            "border_color": (PALETTES["light"]["border"], PALETTES["dark"]["border"]),
        }
        self.kpi_total = StatCard(row, "TOTAL NUMBERS", "#38BDF8", **card_kw)
        self.kpi_total.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.kpi_otp = StatCard(row, "OTP SENT", "#10B981", **card_kw)
        self.kpi_otp.grid(row=0, column=1, sticky="ew", padx=6)

        self.kpi_blocked = StatCard(row, "BLOCKED", "#F59E0B", **card_kw)
        self.kpi_blocked.grid(row=0, column=2, sticky="ew", padx=6)

        self.kpi_errors = StatCard(row, "ERRORS / UNKNOWN", "#F43F5E", **card_kw)
        self.kpi_errors.grid(row=0, column=3, sticky="ew", padx=6)

        self.kpi_elapsed = StatCard(row, "ELAPSED", "#A78BFA", **card_kw)
        self.kpi_elapsed.grid(row=0, column=4, sticky="ew", padx=(6, 0))

    def _build_progress_bar(self, p: dict[str, str]) -> None:
        bar = ctk.CTkFrame(
            self.root,
            corner_radius=10,
            border_width=1,
            fg_color="transparent",
            border_color=(PALETTES["light"]["border"], PALETTES["dark"]["border"]),
        )
        bar.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 8))
        bar.grid_columnconfigure(0, weight=1)

        self.progress = ctk.CTkProgressBar(bar, height=10, progress_color="#10B981")
        self.progress.grid(row=0, column=0, sticky="ew", padx=14, pady=10)
        self.progress.set(0)

        self.status_lbl = ctk.CTkLabel(
            bar,
            text="Ready",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            text_color=(PALETTES["light"]["muted"], PALETTES["dark"]["muted"]),
        )
        self.status_lbl.grid(row=0, column=1, padx=(0, 14), pady=10)

    def _build_main_workspace(self, p: dict[str, str]) -> None:
        ws = ctk.CTkFrame(self.root, fg_color="transparent")
        ws.grid(row=3, column=0, sticky="nsew", padx=16, pady=(0, 8))
        ws.grid_columnconfigure(0, weight=0, minsize=360)
        ws.grid_columnconfigure(1, weight=1)
        ws.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(ws, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(0, weight=0)
        left.grid_rowconfigure(1, weight=1, minsize=250)

        self.settings_card = ctk.CTkScrollableFrame(
            left,
            height=235,
            corner_radius=12,
            border_width=2,
            fg_color="transparent",
            border_color="#008080",
        )
        self.settings_card.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        self._build_settings_card(self.settings_card)

        numbers_card = ctk.CTkFrame(
            left,
            corner_radius=12,
            border_width=1,
            fg_color="transparent",
            border_color=(PALETTES["light"]["border"], PALETTES["dark"]["border"]),
        )
        numbers_card.grid(row=1, column=0, sticky="nsew")
        self._build_numbers_card(numbers_card)

        self._build_right_tabs(ws)

    def _build_settings_card(self, parent: ctk.CTkFrame) -> None:
        ctk.CTkLabel(
            parent,
            text="Browser Configuration",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        ).pack(anchor="w", padx=14, pady=(10, 6))

        ep_row = ctk.CTkFrame(parent, fg_color="transparent")
        ep_row.pack(fill="x", padx=14, pady=(0, 8))
        ctk.CTkLabel(
            ep_row,
            text="Endpoint:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="left", padx=(0, 8))
        self.endpoint_menu = ctk.CTkOptionMenu(
            ep_row,
            values=list(REG_ENDPOINTS.keys()),
            height=28,
            fg_color="#008080",
            button_color="#006666",
            button_hover_color="#20B2AA",
        )
        self.endpoint_menu.set("Web Signup (facebook.com/reg/?_rdr)")
        self.endpoint_menu.pack(side="left", fill="x", expand=True)

        lang_row = ctk.CTkFrame(parent, fg_color="transparent")
        lang_row.pack(fill="x", padx=14, pady=(0, 8))
        ctk.CTkLabel(
            lang_row,
            text="Language:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="left", padx=(0, 8))
        self.language_menu = ctk.CTkOptionMenu(
            lang_row,
            values=list(LANGUAGE_OPTIONS.keys()),
            height=28,
            fg_color="#008080",
            button_color="#006666",
            button_hover_color="#20B2AA",
        )
        self.language_menu.set("Mix Language (All)")
        self.language_menu.pack(side="left", fill="x", expand=True)

        pw_row = ctk.CTkFrame(parent, fg_color="transparent")
        pw_row.pack(fill="x", padx=14, pady=(0, 8))
        ctk.CTkLabel(
            pw_row,
            text="Custom Pass:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="left", padx=(0, 8))
        self.custom_password_var = tk.StringVar(value="")
        ctk.CTkEntry(
            pw_row,
            textvariable=self.custom_password_var,
            placeholder_text="Auto random if empty",
            height=28,
            font=ctk.CTkFont(family="Consolas", size=12),
        ).pack(side="left", fill="x", expand=True)

        rs_row = ctk.CTkFrame(parent, fg_color="transparent")
        rs_row.pack(fill="x", padx=14, pady=(0, 8))
        ctk.CTkLabel(
            rs_row,
            text="Resend Code:",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="left", padx=(0, 8))
        self.resend_count_var = tk.StringVar(value="5")
        self.resend_combo = ctk.CTkComboBox(
            rs_row,
            values=["0", "1", "2", "3", "4", "5", "6", "7", "10"],
            variable=self.resend_count_var,
            height=28,
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
        )
        self.resend_combo.pack(side="left", fill="x", expand=True)

        rsd_row = ctk.CTkFrame(parent, fg_color="transparent")
        rsd_row.pack(fill="x", padx=14, pady=(0, 8))
        ctk.CTkLabel(
            rsd_row,
            text="Resend Delay (s):",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="left", padx=(0, 8))
        self.resend_delay_var = tk.StringVar(value="8")
        self.resend_delay_combo = ctk.CTkComboBox(
            rsd_row,
            values=["3", "5", "8", "10", "15", "20", "30"],
            variable=self.resend_delay_var,
            height=28,
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
        )
        self.resend_delay_combo.pack(side="left", fill="x", expand=True)

        th_row = ctk.CTkFrame(parent, fg_color="transparent")
        th_row.pack(fill="x", padx=14)
        ctk.CTkLabel(
            th_row,
            text="Concurrent Browsers",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color=(PALETTES["light"]["muted"], PALETTES["dark"]["muted"]),
        ).pack(side="left")
        self.threads_var = tk.IntVar(value=3)
        self.threads_text_var = tk.StringVar(value="3")
        self.threads_entry = ctk.CTkEntry(
            th_row,
            textvariable=self.threads_text_var,
            width=54,
            height=26,
            justify="center",
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
        )
        self.threads_entry.pack(side="right")
        self.threads_text_var.trace_add("write", self._on_threads_entry_change)

        self.threads_slider = ctk.CTkSlider(
            parent,
            from_=1,
            to=30,
            number_of_steps=29,
            variable=self.threads_var,
            command=self._on_threads_slider_change,
        )
        self.threads_slider.pack(fill="x", padx=14, pady=(2, 8))

        self.send_sms_wait_otp_var = tk.BooleanVar(value=True)
        self.manual_otp_confirm_var = tk.BooleanVar(value=False)
        self.virtual_device_var = tk.BooleanVar(value=True)
        self.headless_var = tk.BooleanVar(value=False)
        self.separate_profile_var = tk.BooleanVar(value=True)
        self.incognito_var = tk.BooleanVar(value=True)

        sw = ctk.CTkFrame(parent, fg_color="transparent")
        sw.pack(fill="x", padx=14, pady=(0, 8))
        self._add_on_off_row(sw, "Virtual Device Mode (360x640 Mobile)", self.virtual_device_var, bold=True)
        self._add_on_off_row(sw, "Manual OTP Confirm (Save Cookie)", self.manual_otp_confirm_var, on_change=self._on_toggle_manual_otp)
        self._add_on_off_row(sw, "Send SMS OTP & Close (4.5s)", self.send_sms_wait_otp_var, on_change=self._on_toggle_send_close)
        self._add_on_off_row(sw, "Headless Mode (Hide Chrome)", self.headless_var)
        self._add_on_off_row(sw, "Separate Profile per Thread", self.separate_profile_var)
        self._add_on_off_row(sw, "Incognito Mode", self.incognito_var)

        px_hdr = ctk.CTkFrame(parent, fg_color="transparent")
        px_hdr.pack(fill="x", padx=14, pady=(4, 4))
        ctk.CTkLabel(
            px_hdr,
            text="Proxies (Optional)",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="left")
        self.proxy_count_lbl = ctk.CTkLabel(
            px_hdr,
            text="Direct (0)",
            font=ctk.CTkFont(family="Consolas", size=11),
            text_color=(PALETTES["light"]["muted"], PALETTES["dark"]["muted"]),
        )
        self.proxy_count_lbl.pack(side="right")

        px_btns = ctk.CTkFrame(parent, fg_color="transparent")
        px_btns.pack(fill="x", padx=14, pady=(0, 10))
        ctk.CTkButton(
            px_btns,
            text="Load proxies.txt",
            height=28,
            fg_color="#008080",
            hover_color="#20B2AA",
            command=self.on_load_proxies,
        ).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(
            px_btns,
            text="Clear",
            width=65,
            height=28,
            fg_color=("gray82", "#334155"),
            hover_color=("gray74", "#475569"),
            text_color=("gray10", "#F8FAFC"),
            command=self.on_clear_proxies,
        ).pack(side="right")

    def _build_numbers_card(self, parent: ctk.CTkFrame) -> None:
        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(10, 6))
        ctk.CTkLabel(
            top,
            text="Phone Numbers",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
        ).pack(side="left")
        self.input_count_badge = ctk.CTkLabel(
            top,
            text="0 unique",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            fg_color="transparent",
            corner_radius=6,
            padx=8,
            pady=2,
        )
        self.input_count_badge.pack(side="right")

        btn_row = ctk.CTkFrame(parent, fg_color="transparent")
        btn_row.pack(fill="x", padx=14, pady=(0, 6))
        btn_kw = {
            "height": 28,
            "fg_color": ("gray82", "#334155"),
            "hover_color": ("gray74", "#475569"),
            "text_color": ("gray10", "#F8FAFC"),
        }
        ctk.CTkButton(btn_row, text="Import File", width=90, command=self.on_import_numbers, **btn_kw).pack(
            side="left", padx=(0, 6)
        )
        ctk.CTkButton(btn_row, text="Paste", width=65, command=self.on_paste_numbers, **btn_kw).pack(
            side="left", padx=(0, 6)
        )
        ctk.CTkButton(btn_row, text="Dedupe", width=65, command=self.on_dedupe_numbers, **btn_kw).pack(
            side="left", padx=(0, 6)
        )
        ctk.CTkButton(btn_row, text="Clear", width=58, command=self.on_clear_numbers, **btn_kw).pack(side="left")

        self.numbers_text = ctk.CTkTextbox(
            parent,
            height=210,
            font=ctk.CTkFont(family="Consolas", size=12),
            corner_radius=8,
            border_width=1,
            border_color=(PALETTES["light"]["border"], PALETTES["dark"]["border"]),
        )
        self.numbers_text.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        self.numbers_text.bind("<KeyRelease>", lambda _e: self._update_input_count())
        self._load_saved_numbers()

    def _build_right_tabs(self, parent: ctk.CTkFrame) -> None:
        self.tabs = ctk.CTkTabview(
            parent,
            corner_radius=12,
            border_width=1,
            fg_color="transparent",
            border_color=(PALETTES["light"]["border"], PALETTES["dark"]["border"]),
        )
        self.tabs.grid(row=0, column=1, sticky="nsew")
        tab_results = self.tabs.add("Results Table")
        tab_devices = self.tabs.add("Virtual Devices")
        tab_log = self.tabs.add("Activity Log")
        tab_cookies = self.tabs.add("Cookies (UID | Pass | Cookie)")

        dev_top = ctk.CTkFrame(tab_devices, fg_color="transparent")
        dev_top.pack(fill="x", padx=6, pady=(4, 4))
        ctk.CTkLabel(
            dev_top,
            text="Live QBrain Virtual Devices (360x640 Independent Mobile Screens)",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=("#008080", "#4FD1C5"),
        ).pack(side="left")

        self.devices_clock_lbl = ctk.CTkLabel(
            dev_top,
            text=datetime.now().strftime("%Y-%m-%d  |  %I:%M:%S %p"),
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
            text_color=("#006666", "#38B2AC"),
        )
        self.devices_clock_lbl.pack(side="right", padx=(8, 2))
        self._tick_devices_clock()

        self.devices_marquee = MarqueeBanner3D(
            tab_devices,
            text="✦  Facebook Web Creater  ✦  3D RGB Teal Engine  ✦  Live Virtual Devices  ✦",
        )
        self.devices_marquee.pack(fill="x", padx=6, pady=(0, 6))

        self.devices_scroll = ctk.CTkScrollableFrame(tab_devices, fg_color="transparent")
        self.devices_scroll.pack(fill="both", expand=True, padx=4, pady=(0, 6))
        for c in range(4):
            self.devices_scroll.grid_columnconfigure(c, weight=1, uniform="devcol")

        self.devices_log_text = ctk.CTkTextbox(
            tab_devices,
            height=82,
            font=ctk.CTkFont(family="Consolas", size=11),
            corner_radius=8,
            border_width=1,
            border_color=(PALETTES["light"]["border"], PALETTES["dark"]["border"]),
            state="disabled",
        )
        self.devices_log_text.pack(fill="x", padx=6, pady=(0, 6))
        self.devices_log_text.tag_config("INFO", foreground="#94A3B8")
        self.devices_log_text.tag_config("FOUND", foreground="#10B981")
        self.devices_log_text.tag_config("WARN", foreground="#F59E0B")
        self.devices_log_text.tag_config("ERROR", foreground="#F43F5E")

        toolbar = ctk.CTkFrame(tab_results, fg_color="transparent")
        toolbar.pack(fill="x", padx=6, pady=(4, 8))
        self.filter_seg = ctk.CTkSegmentedButton(
            toolbar,
            values=["All", "APPROVED", "FOUND", "BLOCKED", "UNKNOWN", "ERROR"],
            command=lambda _v: self._refresh_tree(),
            height=30,
        )
        self.filter_seg.set("All")
        self.filter_seg.pack(side="left")

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._refresh_tree())
        ctk.CTkEntry(
            toolbar,
            textvariable=self.search_var,
            placeholder_text="Search number or detail...",
            width=220,
            height=30,
        ).pack(side="right")

        tree_wrap = ctk.CTkFrame(tab_results, fg_color="transparent")
        tree_wrap.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        hdr_row = ctk.CTkFrame(tree_wrap, fg_color="transparent", height=26)
        hdr_row.pack(fill="x", padx=4, pady=(0, 2))
        for col_txt, col_w in (("#", 44), ("Phone Number", 150), ("Status", 100), ("Detail", 300), ("Time", 80)):
            ctk.CTkLabel(
                hdr_row,
                text=col_txt,
                width=col_w,
                anchor="w" if col_w >= 150 else "center",
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                text_color="#4FD1C5",
            ).pack(side="left", padx=4)
        self.results_scroll = ctk.CTkScrollableFrame(tree_wrap, fg_color="transparent")
        self.results_scroll.pack(fill="both", expand=True)

        log_bar = ctk.CTkFrame(tab_log, fg_color="transparent")
        log_bar.pack(fill="x", padx=6, pady=(4, 6))
        ctk.CTkLabel(
            log_bar,
            text="Live Execution Log",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="left")
        self.log_summary_label = ctk.CTkLabel(
            log_bar,
            text="OTP Sent: 0  |  Blocked: 0  |  Errors: 0",
            font=ctk.CTkFont(family="Consolas", size=11),
            text_color=(PALETTES["light"]["muted"], PALETTES["dark"]["muted"]),
        )
        self.log_summary_label.pack(side="left", padx=(14, 0))
        ctk.CTkButton(
            log_bar,
            text="Clear Log",
            width=85,
            height=26,
            fg_color=("gray82", "#334155"),
            hover_color=("gray74", "#475569"),
            text_color=("gray10", "#F8FAFC"),
            command=self._clear_log,
        ).pack(side="right")

        self.log_text = ctk.CTkTextbox(
            tab_log,
            font=ctk.CTkFont(family="Consolas", size=12),
            corner_radius=8,
            border_width=1,
            border_color=(PALETTES["light"]["border"], PALETTES["dark"]["border"]),
            state="disabled",
        )
        self.log_text.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.log_text.tag_config("INFO", foreground="#94A3B8")
        self.log_text.tag_config("FOUND", foreground="#10B981")
        self.log_text.tag_config("WARN", foreground="#F59E0B")
        self.log_text.tag_config("ERROR", foreground="#F43F5E")

        ck_top = ctk.CTkFrame(tab_cookies, fg_color="transparent")
        ck_top.pack(fill="x", padx=6, pady=(4, 6))
        ctk.CTkLabel(
            ck_top,
            text="Saved to uid_pass_cookie.txt (UID | Password | Cookie)",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
        ).pack(side="left")

        ck_wrap = ctk.CTkFrame(tab_cookies, fg_color="transparent")
        ck_wrap.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        self.cookies_tree = ttk.Treeview(
            ck_wrap, columns=("uid", "password", "cookie"), show="headings", selectmode="browse"
        )
        self.cookies_tree.heading("uid", text="UID (c_user)")
        self.cookies_tree.heading("password", text="Password")
        self.cookies_tree.heading("cookie", text="Cookie")
        self.cookies_tree.column("uid", width=130, anchor="w", stretch=False)
        self.cookies_tree.column("password", width=130, anchor="w", stretch=False)
        self.cookies_tree.column("cookie", width=480, anchor="w")
        ck_scroll = ctk.CTkScrollbar(ck_wrap, orientation="vertical", command=self.cookies_tree.yview)
        self.cookies_tree.configure(yscrollcommand=ck_scroll.set)
        self.cookies_tree.pack(side="left", fill="both", expand=True)
        ck_scroll.pack(side="right", fill="y", padx=(4, 0))

        self.cookies_menu = tk.Menu(self.root, tearoff=0)
        self.cookies_menu.add_command(label="Copy UID | Password | Cookie", command=self._copy_selected_cookie_line)
        self.cookies_tree.bind("<Button-3>", self._show_cookies_menu)

    def _build_action_bar(self, p: dict[str, str]) -> None:
        bar = ctk.CTkFrame(
            self.root,
            corner_radius=12,
            border_width=1,
            fg_color="transparent",
            border_color=(PALETTES["light"]["border"], PALETTES["dark"]["border"]),
        )
        bar.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 14))

        self.start_btn = ctk.CTkButton(
            bar,
            text="START",
            width=120,
            height=36,
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            command=self.on_start,
        )
        self._apply_3d_btn(self.start_btn, base_fg="#008080", hover_fg="#20B2AA", active_fg="#006666")
        self.start_btn.pack(side="left", padx=(12, 8), pady=10)

        self.stop_btn = ctk.CTkButton(
            bar,
            text="STOP",
            width=100,
            height=36,
            fg_color="#F43F5E",
            hover_color="#E11D48",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            state="disabled",
            command=self.on_stop,
        )
        self.stop_btn.pack(side="left", padx=(0, 12), pady=10)

        sec_kw = {
            "height": 34,
            "fg_color": ("gray82", "#334155"),
            "hover_color": ("gray74", "#475569"),
            "text_color": ("gray10", "#F8FAFC"),
        }
        ctk.CTkButton(bar, text="Copy Found", width=105, command=self.on_copy_found, **sec_kw).pack(
            side="left", padx=(0, 6), pady=10
        )
        ctk.CTkButton(bar, text="Save CSV", width=95, command=self.on_save_csv, **sec_kw).pack(
            side="left", padx=(0, 6), pady=10
        )
        ctk.CTkButton(bar, text="Save Found TXT", width=120, command=self.on_save_found_txt, **sec_kw).pack(
            side="left", padx=(0, 6), pady=10
        )

        self.otp_prompt_lbl = ctk.CTkLabel(
            bar,
            text="OTP: Idle",
            font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            text_color=(PALETTES["light"]["muted"], PALETTES["dark"]["muted"]),
        )
        self.otp_prompt_lbl.pack(side="left", padx=(10, 6), pady=10)

        self.otp_input_var = tk.StringVar(value="")
        self.otp_entry = ctk.CTkEntry(
            bar,
            textvariable=self.otp_input_var,
            placeholder_text="5-digit OTP",
            width=105,
            height=32,
            state="disabled",
            font=ctk.CTkFont(family="Consolas", size=12, weight="bold"),
        )
        self.otp_entry.pack(side="left", padx=(0, 6), pady=10)
        self.otp_entry.bind("<Return>", lambda _e: self.on_confirm_otp())

        self.otp_confirm_btn = ctk.CTkButton(
            bar,
            text="Confirm OTP",
            width=105,
            height=32,
            fg_color="#3B82F6",
            hover_color="#2563EB",
            state="disabled",
            command=self.on_confirm_otp,
        )
        self.otp_confirm_btn.pack(side="left", padx=(0, 6), pady=10)

        self.otp_skip_btn = ctk.CTkButton(
            bar,
            text="Skip",
            width=65,
            state="disabled",
            command=self.on_skip_otp,
            **sec_kw,
        )
        self.otp_skip_btn.pack(side="left", padx=(0, 6), pady=10)

        ctk.CTkButton(bar, text="Clear Results", width=110, command=self.on_clear_results, **sec_kw).pack(
            side="right", padx=(0, 12), pady=10
        )

    def _apply_treeview_style(self) -> None:
        style = ttk.Style()
        style.theme_use("default")
        p = self._palette()
        style.configure(
            "Treeview",
            background=p["card"],
            foreground=p["text"],
            fieldbackground=p["card"],
            borderwidth=0,
            rowheight=28,
            font=("Consolas", 10),
        )
        style.configure(
            "Treeview.Heading",
            background=p["card_alt"],
            foreground=p["text"],
            relief="flat",
            font=("Segoe UI", 10, "bold"),
        )
        style.map("Treeview", background=[("selected", "#008080")], foreground=[("selected", "#FFFFFF")])

    def _on_theme_change(self, value: str) -> None:
        ctk.set_appearance_mode(value)
        self._apply_treeview_style()

    def _check_update_async(self, silent: bool = True) -> None:
        """Check GitHub for a newer version; auto-download, restart, and reopen if found."""
        def worker() -> None:
            try:
                has_update, remote_ver, files = check_for_update()
            except Exception as exc:
                if not silent:
                    self.root.after(0, lambda: messagebox.showwarning("Update Check", f"Could not check updates:\n{exc}"))
                return

            if not has_update:
                if not silent:
                    self.root.after(
                        0,
                        lambda: messagebox.showinfo("Up to Date", f"You are running the latest version (v{remote_ver})."),
                    )
                return

            self._log(f"[Updater] New version v{remote_ver} found! Downloading update...", "FOUND")
            self.root.after(0, lambda: self.status_lbl.configure(text=f"Updating to v{remote_ver}..."))
            try:
                download_and_apply_update(files)
            except Exception as exc:
                self._log(f"[Updater] Download failed: {exc}", "ERROR")
                if not silent:
                    self.root.after(0, lambda: messagebox.showerror("Update Failed", f"Download error:\n{exc}"))
                return

            def do_restart() -> None:
                self._log(f"[Updater] Updated to v{remote_ver}. Restarting...", "FOUND")
                restart_application()
                self.on_exit()

            self.root.after(200, do_restart)

        threading.Thread(target=worker, daemon=True).start()

    def _update_clock(self) -> None:
        self.clock_lbl.configure(text=datetime.now().strftime("%Y-%m-%d  %H:%M:%S"))
        if self.running and self.start_ts:
            self.kpi_elapsed.set_value(format_duration(time.time() - self.start_ts))
        self.root.after(1000, self._update_clock)

    def _add_on_off_row(
        self,
        parent: ctk.CTkFrame,
        label: str,
        var: tk.BooleanVar,
        bold: bool = False,
        on_change=None,
    ) -> None:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=3)
        ctk.CTkLabel(
            row,
            text=label,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold" if bold else "normal"),
        ).pack(side="left")

        btn = ctk.CTkButton(
            row,
            text="",
            width=56,
            height=24,
            corner_radius=6,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
        )
        btn.pack(side="right")

        def sync(*_) -> None:
            is_on = var.get()
            btn.configure(
                text="ON" if is_on else "OFF",
                fg_color="#008080" if is_on else "#334155",
                hover_color="#20B2AA" if is_on else "#475569",
                text_color="#FFFFFF" if is_on else "#94A3B8",
            )

        def toggle() -> None:
            var.set(not var.get())
            if on_change is not None:
                on_change()

        btn.configure(command=toggle)
        var.trace_add("write", sync)
        sync()

    def _on_toggle_manual_otp(self) -> None:
        if self.manual_otp_confirm_var.get():
            self.send_sms_wait_otp_var.set(False)

    def _on_toggle_send_close(self) -> None:
        if self.send_sms_wait_otp_var.get():
            self.manual_otp_confirm_var.set(False)

    def _on_threads_slider_change(self, val: float) -> None:
        self.threads_text_var.set(str(int(round(val))))

    def _on_threads_entry_change(self, *_) -> None:
        raw = self.threads_text_var.get().strip()
        if raw.isdigit():
            n = max(1, min(30, int(raw)))
            self.threads_var.set(n)

    def _save_numbers_to_disk(self, nums: list[str] | None = None) -> None:
        if nums is None:
            nums = parse_numbers(self.numbers_text.get("1.0", "end"))
        try:
            SAVED_NUMBERS_FILE.write_text("\n".join(nums) + ("\n" if nums else ""), encoding="utf-8")
        except OSError:
            pass

    def _load_saved_numbers(self) -> None:
        if SAVED_NUMBERS_FILE.is_file():
            content = SAVED_NUMBERS_FILE.read_text(encoding="utf-8", errors="ignore").strip()
            if content:
                self.numbers_text.insert("1.0", content + "\n")
                self._update_input_count(save=False)

    def _update_input_count(self, save: bool = True) -> None:
        nums = parse_numbers(self.numbers_text.get("1.0", "end"))
        self.input_count_badge.configure(text=f"{len(nums)} unique")
        if save:
            self._save_numbers_to_disk(nums)

    def _remove_number_from_input(self, number: str) -> None:
        """Remove a consumed number from the Phone Numbers box and saved_numbers.txt."""
        def apply() -> None:
            nums = parse_numbers(self.numbers_text.get("1.0", "end"))
            remaining = [n for n in nums if n != number]
            if len(remaining) != len(nums):
                self.numbers_text.delete("1.0", "end")
                if remaining:
                    self.numbers_text.insert("1.0", "\n".join(remaining) + "\n")
                self._update_input_count(save=True)

        self.root.after(0, apply)

    def on_import_numbers(self) -> None:
        path = filedialog.askopenfilename(
            title="Select Numbers File",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not path:
            return
        content = Path(path).read_text(encoding="utf-8", errors="ignore")
        self.numbers_text.delete("1.0", "end")
        self.numbers_text.insert("1.0", content.strip() + "\n")
        self._update_input_count()
        self._log(f"Imported numbers from {os.path.basename(path)}", "INFO")

    def on_paste_numbers(self) -> None:
        try:
            clip = self.root.clipboard_get()
        except tk.TclError:
            return
        if clip.strip():
            self.numbers_text.insert("end", ("\n" if self.numbers_text.get("1.0", "end").strip() else "") + clip.strip() + "\n")
            self._update_input_count()

    def on_dedupe_numbers(self) -> None:
        nums = parse_numbers(self.numbers_text.get("1.0", "end"))
        self.numbers_text.delete("1.0", "end")
        if nums:
            self.numbers_text.insert("1.0", "\n".join(nums) + "\n")
        self._update_input_count()

    def on_clear_numbers(self) -> None:
        self.numbers_text.delete("1.0", "end")
        self._update_input_count()

    def on_load_proxies(self) -> None:
        path = filedialog.askopenfilename(
            title="Select Proxies File",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
        )
        if not path:
            return
        lines = [
            ln.strip()
            for ln in Path(path).read_text(encoding="utf-8", errors="ignore").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        self.proxies = lines
        self._proxy_idx = 0
        self.proxy_count_lbl.configure(text=f"{len(lines)} loaded" if lines else "Direct (0)")
        self._log(f"[Proxy] Loaded {len(lines)} proxy(s) from {os.path.basename(path)}", "INFO")

    def on_clear_proxies(self) -> None:
        self.proxies = []
        self._proxy_idx = 0
        self.proxy_count_lbl.configure(text="Direct (0)")
        self._log("[Proxy] Cleared proxies (Direct connection).", "INFO")

    def _get_next_proxy(self) -> str | None:
        if not self.proxies:
            return None
        with self.lock:
            px = self.proxies[self._proxy_idx % len(self.proxies)]
            self._proxy_idx += 1
            return px

    def _log(self, msg: str, level: str = "INFO") -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] {msg}\n"

        def append() -> None:
            self.log_text.configure(state="normal")
            self.log_text.insert("end", line, level)
            self.log_text.see("end")
            self.log_text.configure(state="disabled")
            if hasattr(self, "devices_log_text"):
                self.devices_log_text.configure(state="normal")
                self.devices_log_text.insert("end", line, level)
                self.devices_log_text.see("end")
                self.devices_log_text.configure(state="disabled")

        self.root.after(0, append)

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _row_matches_filter(self, number: str, status: str, detail: str) -> bool:
        flt = self.filter_seg.get()
        if flt != "All" and status != flt:
            return False
        q = self.search_var.get().strip().lower()
        if q and q not in number.lower() and q not in detail.lower() and q not in status.lower():
            return False
        return True

    def _refresh_tree(self) -> None:
        for w in self.results_scroll.winfo_children():
            w.destroy()
        with self.lock:
            rows = list(self.results)
        matched = [r for r in rows if self._row_matches_filter(r[1], r[2], r[3])][-150:]
        for row in matched:
            rf = ctk.CTkFrame(self.results_scroll, fg_color="transparent", height=24)
            rf.pack(fill="x", pady=1)
            st_col = "#4ADE80" if row[2] in ("APPROVED", "FOUND") else ("#F87171" if row[2] in ("BLOCKED", "ERROR") else "#FACC15")
            for val, w, col in ((str(row[0]), 44, "#94A3B8"), (str(row[1]), 150, "#F8FAFC"), (str(row[2]), 100, st_col), (str(row[3]), 300, "#E2E8F0"), (str(row[4]), 80, "#94A3B8")):
                ctk.CTkLabel(
                    rf,
                    text=val[:45],
                    width=w,
                    anchor="w" if w >= 150 else "center",
                    font=ctk.CTkFont(family="Consolas", size=11),
                    text_color=col,
                ).pack(side="left", padx=4)

    def _rebuild_virtual_device_cards(self, count: int) -> None:
        for w in self.devices_scroll.winfo_children():
            w.destroy()
        self.device_cards.clear()

        cols = min(6, max(1, count)) if count >= 4 else max(1, count)
        for c in range(6):
            self.devices_scroll.grid_columnconfigure(c, weight=1 if c < cols else 0, uniform="devcol")

        for idx in range(count):
            r, c = divmod(idx, cols)
            card = ctk.CTkFrame(
                self.devices_scroll,
                corner_radius=12,
                border_width=2,
                border_color="#008080",
                fg_color="transparent",
            )
            card.grid(row=r, column=c, sticky="nsew", padx=6, pady=6)

            hdr = ctk.CTkLabel(
                card,
                text=f"Device {idx + 1}",
                font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
                text_color=("#008080", "#4FD1C5"),
            )
            hdr.pack(anchor="w", padx=10, pady=(8, 2))

            num_lbl = ctk.CTkLabel(
                card,
                text="Idle",
                font=ctk.CTkFont(family="Consolas", size=11, weight="bold"),
            )
            num_lbl.pack(anchor="w", padx=10)

            st_lbl = ctk.CTkLabel(
                card,
                text="Waiting...",
                font=ctk.CTkFont(family="Segoe UI", size=11),
                text_color="#94A3B8",
            )
            st_lbl.pack(anchor="w", padx=10, pady=(0, 6))

            img_lbl = ctk.CTkLabel(
                card,
                text="Virtual Device Connecting...",
                width=140,
                height=248,
                fg_color="#050B14",
                corner_radius=8,
                text_color="#4FD1C5",
            )
            img_lbl.pack(padx=10, pady=(0, 10))

            self.device_cards[idx] = {
                "card": card,
                "num_lbl": num_lbl,
                "st_lbl": st_lbl,
                "img_lbl": img_lbl,
                "ctk_img": None,
            }

    def _update_virtual_device_card(
        self,
        device_index: int,
        number: str,
        status: str,
        png_bytes: bytes | None,
        badge_color: str | None = None,
    ) -> None:
        ctk_img = None
        if png_bytes:
            try:
                pil_img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
                pil_img.thumbnail((140, 248))
                ctk_img = ctk.CTkImage(light_image=pil_img, dark_image=pil_img, size=pil_img.size)
            except Exception:
                ctk_img = None

        def apply() -> None:
            info = self.device_cards.get(device_index)
            if not info:
                return
            info["num_lbl"].configure(text=number)
            info["st_lbl"].configure(text=status)
            if badge_color:
                info["card"].configure(border_color=badge_color)
                info["st_lbl"].configure(text_color=badge_color)
            if ctk_img is not None:
                info["ctk_img"] = ctk_img
                info["img_lbl"].configure(image=ctk_img, text="")

        self.root.after(0, apply)

    def _save_confirm_number(self, number: str) -> None:
        """Append number to confirm_nmber.txt if not already recorded."""
        with self.lock:
            existing: set[str] = set()
            if CONFIRM_NUMBERS_FILE.is_file():
                existing = {
                    ln.strip()
                    for ln in CONFIRM_NUMBERS_FILE.read_text(encoding="utf-8", errors="ignore").splitlines()
                    if ln.strip()
                }
            if number not in existing:
                with open(CONFIRM_NUMBERS_FILE, "a", encoding="utf-8") as f:
                    f.write(number + "\n")

    def _save_approved_cookie(self, uid: str, password: str, cookie_str: str) -> None:
        """Save approved account to uid_pass_cookie.txt in 'uid | password | cookie' format."""
        line = f"{uid} | {password} | {cookie_str}"
        with self.lock:
            with open(UID_PASS_COOKIE_FILE, "a", encoding="utf-8") as f:
                f.write(line + "\n")
            self.cookie_results.append((uid, password, cookie_str))

        def add_row() -> None:
            self.cookies_tree.insert("", "end", values=(uid, password, cookie_str))

        self.root.after(0, add_row)

    def _show_cookies_menu(self, event: tk.Event) -> None:
        row_id = self.cookies_tree.identify_row(event.y)
        if row_id:
            self.cookies_tree.selection_set(row_id)
            self.cookies_menu.tk_popup(event.x_root, event.y_root)

    def _copy_selected_cookie_line(self) -> None:
        sel = self.cookies_tree.selection()
        if sel:
            vals = self.cookies_tree.item(sel[0], "values")
            if len(vals) >= 3:
                self.root.clipboard_clear()
                self.root.clipboard_append(f"{vals[0]} | {vals[1]} | {vals[2]}")

    def _activate_next_otp_prompt(self) -> None:
        with self._otp_ui_lock:
            if self._current_otp_req is not None:
                return
            try:
                req = self._otp_wait_queue.get_nowait()
            except queue.Empty:
                self.root.after(0, lambda: self._set_otp_ui(False, ""))
                return
            self._current_otp_req = req
            num = req[0]
            self.root.after(0, lambda: self._set_otp_ui(True, num))

    def _set_otp_ui(self, active: bool, number: str) -> None:
        if active:
            self.otp_prompt_lbl.configure(text=f"OTP for {number}:", text_color="#38BDF8")
            self.otp_input_var.set("")
            self.otp_entry.configure(state="normal")
            self.otp_confirm_btn.configure(state="normal")
            self.otp_skip_btn.configure(state="normal")
            self.otp_entry.focus_set()
        else:
            self.otp_prompt_lbl.configure(
                text="OTP: Idle",
                text_color=(PALETTES["light"]["muted"], PALETTES["dark"]["muted"]),
            )
            self.otp_input_var.set("")
            self.otp_entry.configure(state="disabled")
            self.otp_confirm_btn.configure(state="disabled")
            self.otp_skip_btn.configure(state="disabled")

    def _request_manual_otp(self, number: str) -> str:
        self._log(f"[OTP] Waiting for Manual OTP for {number}...", "WARN")
        ev = threading.Event()
        holder: list[str] = [""]
        self._otp_wait_queue.put((number, ev, holder))
        self._activate_next_otp_prompt()
        while not ev.is_set() and not self.stop_event.is_set():
            ev.wait(0.3)
        return holder[0]

    def on_confirm_otp(self) -> None:
        code = self.otp_input_var.get().strip()
        if not code:
            return
        with self._otp_ui_lock:
            req = self._current_otp_req
            self._current_otp_req = None
        if req is not None:
            req[2][0] = code
            req[1].set()
        self._activate_next_otp_prompt()

    def on_skip_otp(self) -> None:
        with self._otp_ui_lock:
            req = self._current_otp_req
            self._current_otp_req = None
        if req is not None:
            req[2][0] = ""
            req[1].set()
        self._activate_next_otp_prompt()

    def _record_result(self, number: str, status: str, detail: str, otp_sent: bool) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        with self.lock:
            self.processed_count += 1
            if otp_sent or status in ("FOUND", "APPROVED"):
                if otp_sent or status == "APPROVED":
                    self.otp_sent_count += 1
            elif status == "BLOCKED":
                self.blocked_count += 1
            else:
                self.error_count += 1
            row = (self.processed_count, number, status, detail, ts)
            self.results.append(row)

        def update_ui() -> None:
            if self._row_matches_filter(number, status, detail):
                self.tree.insert("", "end", values=row)
            self.kpi_otp.set_value(self.otp_sent_count)
            self.kpi_blocked.set_value(self.blocked_count)
            self.kpi_errors.set_value(self.error_count)
            self.log_summary_label.configure(
                text=f"OTP Sent: {self.otp_sent_count}  |  Blocked: {self.blocked_count}  |  Errors: {self.error_count}"
            )
            if self.total_targets > 0:
                pct = self.processed_count / self.total_targets
                self.progress.set(pct)
                self.status_lbl.configure(
                    text=f"{self.processed_count}/{self.total_targets} ({int(pct * 100)}%)"
                )

        self.root.after(0, update_ui)

    def _open_browser_container(self, thread_count: int, screen_w: int, screen_h: int) -> None:
        """Open a single top-half Multi-Browser Container window holding all smartphone slots."""
        self._close_browser_container()
        top_h = max(360, int(screen_h * 0.54))
        win = ctk.CTkToplevel(self.root)
        win.title("QBrain — Multi-Browser Container")
        win.geometry(f"{screen_w}x{top_h}+0+0")
        win.configure(fg_color="#05070E")
        self._container_win = win
        self._container_slots = {}

        hdr = ctk.CTkFrame(win, fg_color="#0B1120", height=32, corner_radius=0)
        hdr.pack(fill="x", side="top")
        ctk.CTkLabel(
            hdr,
            text=f"BROWSER CONTAINER  •  Active ({thread_count} Slots)",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color="#4FD1C5",
        ).pack(side="left", padx=12, pady=4)

        grid = ctk.CTkFrame(win, fg_color="#05070E", corner_radius=0)
        grid.pack(fill="both", expand=True, padx=4, pady=4)
        cols = max(7, thread_count) if thread_count <= 7 else max(4, (thread_count + 1) // 2)
        rows = 1 if thread_count <= 7 else 2
        for c in range(cols):
            grid.grid_columnconfigure(c, weight=1, uniform="slot")
        for r in range(rows):
            grid.grid_rowconfigure(r, weight=1, uniform="slot")

        for i in range(thread_count):
            r, c = divmod(i, cols)
            card = ctk.CTkFrame(grid, fg_color="#0B1120", border_width=1, border_color="#008080", corner_radius=6)
            card.grid(row=r, column=c, sticky="nsew", padx=3, pady=3)
            top_bar = ctk.CTkFrame(card, fg_color="#0F172A", height=22, corner_radius=4)
            top_bar.pack(fill="x", side="top")
            ctk.CTkLabel(
                top_bar,
                text=f"Browser {i + 1:02d}",
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
                text_color="#F8FAFC",
            ).pack(side="left", padx=8, pady=1)
            ctk.CTkLabel(
                top_bar,
                text="embedded",
                font=ctk.CTkFont(family="Consolas", size=10),
                text_color="#4ADE80",
            ).pack(side="right", padx=8, pady=1)
            host = tk.Frame(card, bg="#020206", highlightthickness=0, bd=0)
            host.pack(fill="both", expand=True, padx=2, pady=2)
            self._container_slots[i] = host

    def _close_browser_container(self) -> None:
        if self._container_win is not None:
            try:
                if self._container_win.winfo_exists():
                    self._container_win.destroy()
            except Exception:
                pass
        self._container_win = None
        self._container_slots = {}
        self._embedded_hwnds = set()

    def _embed_chrome_into_slot(self, driver: webdriver.Chrome, index: int, attempt: int = 0) -> None:
        """Embed a Chrome window into its smartphone slot inside Multi-Browser Container."""
        host = self._container_slots.get(index)
        if host is None or not host.winfo_exists():
            return
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            found_hwnds: list[int] = []

            EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

            def _cb(hwnd: int, _lparam: int) -> bool:
                if hwnd in self._embedded_hwnds or not user32.IsWindowVisible(hwnd):
                    return True
                buf = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, buf, 256)
                if buf.value == "Chrome_WidgetWin_1":
                    found_hwnds.append(hwnd)
                return True

            user32.EnumWindows(EnumWindowsProc(_cb), 0)
            if not found_hwnds:
                if attempt < 15:
                    self.root.after(150, lambda d=driver, idx=index, att=attempt + 1: self._embed_chrome_into_slot(d, idx, att))
                return
            hwnd = found_hwnds[0]
            self._embedded_hwnds.add(hwnd)
            GWL_STYLE = -16
            WS_CAPTION = 0x00C00000
            WS_THICKFRAME = 0x00040000
            WS_CHILD = 0x40000000
            style = user32.GetWindowLongW(hwnd, GWL_STYLE)
            style = (style & ~WS_CAPTION & ~WS_THICKFRAME) | WS_CHILD
            user32.SetWindowLongW(hwnd, GWL_STYLE, style)
            user32.SetParent(hwnd, host.winfo_id())
            w = max(210, host.winfo_width())
            h = max(320, host.winfo_height())
            user32.MoveWindow(hwnd, 0, 0, w, h, True)
        except Exception:
            pass

    def _set_running_state(self, running: bool) -> None:
        if not running:
            self._close_browser_container()
        self.running = running

        def update() -> None:
            self.start_btn.configure(state="disabled" if running else "normal")
            self.stop_btn.configure(state="normal" if running else "disabled")
            if not running and self.processed_count >= self.total_targets and self.total_targets > 0:
                self.status_lbl.configure(text=f"Done ({self.processed_count}/{self.total_targets})")

        self.root.after(0, update)

    def on_start(self) -> None:
        if self.running:
            return
        numbers = parse_numbers(self.numbers_text.get("1.0", "end"))
        if not numbers:
            messagebox.showwarning("No Numbers", "Please enter or import at least one phone number.")
            return

        self.stop_event = threading.Event()
        run_stop_event = self.stop_event
        self.total_targets = len(numbers)
        self.processed_count = 0
        self.otp_sent_count = 0
        self.blocked_count = 0
        self.error_count = 0
        self.start_ts = time.time()

        self.kpi_total.set_value(self.total_targets)
        self.kpi_otp.set_value(0)
        self.kpi_blocked.set_value(0)
        self.kpi_errors.set_value(0)
        self.kpi_elapsed.set_value("00:00:00")
        self.progress.set(0)
        self.status_lbl.configure(text=f"0/{self.total_targets} (0%)")

        thread_count = max(1, min(30, self.threads_var.get(), len(numbers)))
        selected_ep = self.endpoint_menu.get()
        reg_url = REG_ENDPOINTS.get(selected_ep, "https://www.facebook.com/reg/?_rdr")
        lang_choice = self.language_menu.get()
        custom_password = self.custom_password_var.get().strip()
        try:
            resend_count = max(0, min(50, int(self.resend_count_var.get().strip() or "0")))
        except ValueError:
            resend_count = 0
        try:
            resend_delay_sec = max(1.0, min(120.0, float(self.resend_delay_var.get().strip() or "8")))
        except ValueError:
            resend_delay_sec = 8.0
        is_v65_fb = selected_ep == "Fb Create Web (V65+)"
        if is_v65_fb:
            self._rebuild_virtual_device_cards(thread_count)
            self.tabs.set("Virtual Devices" if (not headless or self.virtual_device_var.get()) else "Activity Log")
            self._set_running_state(True)
            self._log(
                f"Starting Fb Create Web (V65+) | Numbers: {len(numbers)} | Threads: {thread_count}",
                "INFO",
            )
            threading.Thread(
                target=self._run_v65_fb_create_engine,
                args=(numbers, thread_count, run_stop_event),
                daemon=True,
            ).start()
            return

        is_fb_lite = "Facebook Lite" in selected_ep
        headless = True if is_fb_lite else self.headless_var.get()
        virtual_device = True if is_fb_lite else self.virtual_device_var.get()
        separate_profile = self.separate_profile_var.get()
        incognito = self.incognito_var.get()
        manual_otp = self.manual_otp_confirm_var.get()
        wait_otp_sec = 4.5 if self.send_sms_wait_otp_var.get() else 0.5

        self._rebuild_virtual_device_cards(thread_count)
        if headless or is_fb_lite:
            self.tabs.set("Virtual Devices")

        task_queue: queue.Queue[str] = queue.Queue()
        for num in numbers:
            task_queue.put(num)

        self._set_running_state(True)
        self._log(
            f"Starting QBrain Facebook Web Create | Numbers: {len(numbers)} | Devices: {thread_count} | Lang: {lang_choice} | VirtualMobile: {virtual_device} | FBLite: {is_fb_lite} | Headless: {headless}",
            "INFO",
        )

        threading.Thread(
            target=self._run_workers,
            args=(
                run_stop_event,
                task_queue,
                reg_url,
                lang_choice,
                custom_password,
                resend_count,
                resend_delay_sec,
                manual_otp,
                thread_count,
                headless,
                virtual_device,
                is_fb_lite,
                separate_profile,
                incognito,
                wait_otp_sec,
            ),
            daemon=True,
        ).start()

    def _run_workers(
        self,
        run_stop_event: threading.Event,
        task_queue: queue.Queue[str],
        reg_url: str,
        lang_choice: str,
        custom_password: str,
        resend_count: int,
        resend_delay_sec: float,
        manual_otp: bool,
        thread_count: int,
        headless: bool,
        virtual_device: bool,
        is_fb_lite: bool,
        separate_profile: bool,
        incognito: bool,
        wait_otp_sec: float,
    ) -> None:
        workers: list[threading.Thread] = []
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        if not headless:
            self.root.after(0, lambda: self._open_browser_container(thread_count, screen_w, screen_h))
        worker_fn = self._fb_lite_virtual_device_worker if is_fb_lite else self._worker_loop

        for idx in range(thread_count):
            t = threading.Thread(
                target=worker_fn,
                args=(
                    run_stop_event,
                    idx,
                    thread_count,
                    task_queue,
                    reg_url,
                    lang_choice,
                    custom_password,
                    resend_count,
                    resend_delay_sec,
                    manual_otp,
                    headless,
                    virtual_device,
                    separate_profile,
                    incognito,
                    wait_otp_sec,
                    screen_w,
                    screen_h,
                ),
                daemon=True,
            )
            workers.append(t)
            t.start()

        for t in workers:
            t.join()

        if run_stop_event is self.stop_event:
            self._close_all_drivers()
            self.engine.cleanup_temp_profiles()
            self._set_running_state(False)
            self._log("All workers finished.", "INFO")

    def _run_v65_fb_create_engine(
        self, numbers: list[str], thread_count: int, run_stop_event: threading.Event | None = None
    ) -> None:
        """Run V65+ Fb Create Web (fb.jsc) headlessly and stream results into GUI."""
        stop_ev = run_stop_event or self.stop_event
        candidates = [
            Path(r"C:\Users\saifu\Downloads\Telegram Desktop\V65+\V65+\Fb Create Web"),
            BASE_DIR.parent / "V65+" / "V65+" / "Fb Create Web",
            BASE_DIR / "V65+" / "Fb Create Web",
        ]
        mod_dir = next((c for c in candidates if (c / "fb.jsc").is_file()), None)
        if mod_dir is None:
            self._log("[Fb Create Web (V65+)] Error: V65+ 'Fb Create Web' folder (fb.jsc) not found.", "ERROR")
            self._set_running_state(False)
            return

        v65_root = mod_dir.parent
        node_exe = mod_dir / "bin" / "node" / "node.exe"
        if not node_exe.is_file():
            for sib in ("FB Official", "Meta Ai", "IG", "Reset", "meta ai apk", "Fb Create Web"):
                cand = v65_root / sib / "bin" / "node" / "node.exe"
                if cand.is_file():
                    node_exe = cand
                    break
        if not node_exe.is_file():
            self._log(f"[Fb Create Web (V65+)] Error: Portable node.exe not found in {v65_root}", "ERROR")
            self._set_running_state(False)
            return

        try:
            (mod_dir / "numbers.txt").write_text("\n".join(numbers) + "\n", encoding="utf-8")
            (mod_dir / "Number File.txt").write_text("\n".join(numbers) + "\n", encoding="utf-8")
            if self.proxies:
                (mod_dir / "proxies.txt").write_text("\n".join(self.proxies) + "\n", encoding="utf-8")
        except Exception as exc:
            self._log(f"[Fb Create Web (V65+)] Failed to stage numbers.txt: {exc}", "ERROR")
            self._set_running_state(False)
            return

        env = os.environ.copy()
        env["PATH"] = f"{node_exe.parent};{env.get('PATH', '')}"
        fb_mod = v65_root / "FB Official" / "node_modules"
        env["NODE_PATH"] = f"{mod_dir / 'node_modules'};{node_exe.parent / 'node_modules'};{fb_mod}"
        env["FORCE_COLOR"] = "0"

        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc: subprocess.Popen | None = None
        recorded_nums: set[str] = set()
        digits_map = {re.sub(r"[^\d]", "", n): n for n in numbers if re.sub(r"[^\d]", "", n)}
        ansi_re = re.compile(r"\x1b\[[0-9;?]*[mGKHFJABCDsuhl]")
        shim_js = (
            "process.stdin.isTTY=true; "
            "process.stdin.setRawMode=function(){return this;}; "
            "process.stdout.isTTY=true; "
            "process.stdout.columns=120; "
            "require('bytenode'); require('./fb.jsc');"
        )

        try:
            proc = subprocess.Popen(
                [str(node_exe), "-e", shim_js],
                cwd=str(mod_dir),
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                bufsize=0,
                creationflags=creation_flags,
            )
            with self.lock:
                self._active_procs.append(proc)

            sent_prompts: set[str] = set()

            def _handle_line(raw_txt: str) -> None:
                clean = ansi_re.sub("", raw_txt).strip()
                if not clean:
                    return
                low = clean.lower()

                def _send(key: str, tag: str) -> None:
                    if tag in sent_prompts or proc is None or proc.stdin is None:
                        return
                    sent_prompts.add(tag)
                    try:
                        proc.stdin.write(key.encode("utf-8"))
                        proc.stdin.flush()
                    except Exception:
                        pass

                if "select mode" in low or "new create" in low:
                    _send("\r", "mode")
                if "select registration source" in low or "load from phone numbers file" in low or "select number source" in low or "load from file" in low:
                    _send("\r", "src")
                if "custom file path" in low or "numbers file path" in low or "enter file" in low:
                    _send("numbers.txt\r", "path")
                if "worker threads" in low or "enter threads" in low or "how many threads" in low:
                    _send(f"{max(1, min(thread_count, 30))}\r", "threads")
                if "select proxy" in low or "use proxy" in low:
                    _send("1\r", "proxy")
                if "select method" in low or "choose method" in low:
                    _send("1\r", "method")
                if "enter password" in low or "custom password" in low:
                    pw_val = self.custom_password_var.get().strip()
                    _send((pw_val + "\r") if pw_val else "\r", "pw")
                if "press any key" in low or "press enter" in low:
                    _send("\r", "anykey")

                noise_markers = (
                    "ignoring extra certs",
                    "scraper king",
                    "t.me/scraper_king",
                    "premium license",
                    "verifying license",
                    "your hwid",
                    "license: licensed",
                    "target",
                    "version",
                    "tool      :",
                    "author",
                    "telegram",
                    "select mode",
                    "page create",
                    "select registration source",
                    "load from phone numbers file",
                    "load outlook accounts",
                    "auto tempmail services",
                    "auto fetch from nexaotp",
                    "auto fetch from voltx",
                    "auto fetch from stex",
                    "auto fetch from sms bower",
                    "auto fetch from zenex",
                    "custom file path",
                    "exit program",
                )
                if (
                    any(m in low for m in noise_markers)
                    or any(ch in clean for ch in ("╔", "╗", "╚", "╝", "═", "┌", "┐", "└", "┘", "─", "│", "___", "|___"))
                    or clean.startswith(("+", "|", "_"))
                ):
                    return

                lvl = (
                    "FOUND"
                    if any(k in low for k in ("new create", "confirm otp", "success", "otp", "sent", "2fa", "ok:"))
                    else ("WARN" if any(k in low for k in ("block", "limit", "checkpoint", "error", "fail")) else "INFO")
                )
                self._log(f"[V65+ FB Create] {clean[:140]}", lvl)

                for idx_num, ld in enumerate(re.findall(r"\d{7,15}", clean)):
                    orig = digits_map.get(ld)
                    if orig:
                        dev_idx = idx_num % max(1, thread_count)
                        if orig not in recorded_nums:
                            if any(k in low for k in ("success", "otp", "sent", "found", "2fa", "triggered")):
                                recorded_nums.add(orig)
                                self._remove_number_from_input(orig)
                                self._save_confirm_number(orig)
                                self._record_result(orig, "FOUND", clean[:70], True)
                                self._update_virtual_device_card(dev_idx, orig, f"FOUND: {clean[:28]}", None, "#10B981")
                            elif any(k in low for k in ("no account", "not found", "no user", "failed", "invalid")):
                                recorded_nums.add(orig)
                                self._remove_number_from_input(orig)
                                self._record_result(orig, "UNKNOWN", clean[:70], False)
                                self._update_virtual_device_card(dev_idx, orig, f"UNKNOWN: {clean[:26]}", None, "#F43F5E")
                            elif any(k in low for k in ("block", "limit", "checkpoint", "429", "rate")):
                                recorded_nums.add(orig)
                                self._remove_number_from_input(orig)
                                self._record_result(orig, "BLOCKED", clean[:70], False)
                                self._update_virtual_device_card(dev_idx, orig, f"BLOCKED: {clean[:26]}", None, "#F59E0B")
                            else:
                                self._update_virtual_device_card(dev_idx, orig, f"Running: {clean[:26]}", None, "#20B2AA")

            buf = ""
            if proc.stdout is not None:
                fd = proc.stdout.fileno()
                while not stop_ev.is_set():
                    try:
                        chunk = os.read(fd, 1024)
                    except Exception:
                        break
                    if not chunk:
                        break
                    buf += chunk.decode("utf-8", errors="replace")
                    while "\n" in buf or "\r" in buf:
                        idx_n = buf.find("\n")
                        idx_r = buf.find("\r")
                        split_at = min(x for x in (idx_n, idx_r) if x >= 0)
                        line = buf[:split_at]
                        buf = buf[split_at + 1 :]
                        _handle_line(line)
                    if buf.rstrip().endswith((":", ">", "?")):
                        _handle_line(buf)
                        buf = ""
            if buf:
                _handle_line(buf)

            if stop_ev.is_set() and proc.poll() is None:
                proc.terminate()
                self._log("[Fb Create Web (V65+)] Stopped by user.", "WARN")
        except Exception as exc:
            self._log(f"[Fb Create Web (V65+)] Engine error: {exc}", "ERROR")
        finally:
            if proc is not None:
                with self.lock:
                    if proc in self._active_procs:
                        self._active_procs.remove(proc)
                if proc.poll() is None:
                    try:
                        proc.kill()
                    except Exception:
                        pass
            if stop_ev is self.stop_event:
                self._set_running_state(False)
            self._log("[Fb Create Web (V65+)] Engine session finished.", "INFO")

    def _fb_lite_virtual_device_worker(
        self,
        run_stop_event: threading.Event,
        index: int,
        thread_count: int,
        task_queue: queue.Queue[str],
        reg_url: str,
        lang_choice: str,
        custom_password: str,
        resend_count: int,
        resend_delay_sec: float,
        manual_otp: bool,
        headless: bool,
        virtual_device: bool,
        separate_profile: bool,
        incognito: bool,
        wait_otp_sec: float,
        screen_w: int,
        screen_h: int,
    ) -> None:
        """Persistent Virtual Device worker exclusively for Facebook Lite mode."""
        driver: webdriver.Chrome | None = None
        try:
            while not run_stop_event.is_set():
                try:
                    number = task_queue.get_nowait()
                except queue.Empty:
                    break

                self._remove_number_from_input(number)
                self._update_virtual_device_card(index, number, "Running...", None, "#20B2AA")
                try:
                    if driver is None:
                        proxy = self._get_next_proxy()
                        accept_lang = resolve_accept_language(lang_choice, number, index)
                        self._log(f"[Device {index + 1}] Booting Persistent Virtual Device ({accept_lang.split(',')[0]})...", "INFO")
                        driver = self.engine.create_driver(
                            index=index,
                            thread_count=thread_count,
                            headless=headless,
                            separate_profile=separate_profile,
                            incognito=incognito,
                            proxy=proxy,
                            accept_lang=accept_lang,
                            screen_w=screen_w,
                            screen_h=screen_h,
                            mobile_virtual=True,
                        )
                        with self.lock:
                            self.active_drivers.append(driver)

                    otp_cb = self._request_manual_otp if manual_otp else None

                    def _next_num_fb_lite(old_num: str, reason: str) -> str | None:
                        self._record_result(old_num, "UNKNOWN", reason, False)
                        self._log(f"[Device {index + 1}] {old_num} -> {reason}, switching number...", "WARN")
                        try:
                            nxt = task_queue.get_nowait()
                        except queue.Empty:
                            return None
                        task_queue.task_done()
                        self._remove_number_from_input(nxt)
                        self._update_virtual_device_card(index, nxt, "Switched Number...", None, "#20B2AA")
                        return nxt

                    status, detail, otp_sent, pw_used, uid, cookie_str = self.engine.run_fb_create(
                        driver=driver,
                        reg_url=reg_url,
                        number=number,
                        stop_event=run_stop_event,
                        wait_after_otp_sec=wait_otp_sec,
                        custom_password=custom_password,
                        resend_count=resend_count,
                        resend_delay_sec=resend_delay_sec,
                        otp_provider=otp_cb,
                        on_otp_sent=self._save_confirm_number,
                        on_screen_update=self._update_virtual_device_card,
                        device_index=index,
                        on_log=self._log,
                        next_number_provider=_next_num_fb_lite,
                    )
                    if run_stop_event.is_set() or status == "STOPPED":
                        break
                    if status == "APPROVED" and uid and cookie_str:
                        self._save_approved_cookie(uid, pw_used, cookie_str)

                    badge = "#10B981" if status in ("FOUND", "APPROVED") else ("#F59E0B" if status == "BLOCKED" else "#F43F5E")
                    self._update_virtual_device_card(index, number, f"{status}: {detail[:30]}", None, badge)
                    self._record_result(number, status, detail, otp_sent)
                    lvl = "FOUND" if status in ("FOUND", "APPROVED") else ("WARN" if status == "BLOCKED" else "ERROR")
                    self._log(f"[Device {index + 1}] {number} -> {status}: {detail}", lvl)

                    # Clear browser data after each number; reboot fresh device only if blocked
                    self.engine.clear_browser_data(driver)
                    if status == "BLOCKED":
                        self._quit_driver(driver)
                        driver = None
                except Exception as exc:
                    if run_stop_event.is_set():
                        break
                    self._update_virtual_device_card(index, number, f"ERROR: {str(exc)[:28]}", None, "#F43F5E")
                    self._record_result(number, "ERROR", str(exc)[:70], False)
                    self._log(f"[Device {index + 1}] {number} -> ERROR: {exc}", "ERROR")
                    if driver is not None:
                        self.engine.clear_browser_data(driver)
                        self._quit_driver(driver)
                        driver = None
                finally:
                    task_queue.task_done()
        finally:
            if driver is not None:
                self.engine.clear_browser_data(driver)
                self._quit_driver(driver)
            self._update_virtual_device_card(index, "Idle", "Completed", None, "#008080")

    def _worker_loop(
        self,
        run_stop_event: threading.Event,
        index: int,
        thread_count: int,
        task_queue: queue.Queue[str],
        reg_url: str,
        lang_choice: str,
        custom_password: str,
        resend_count: int,
        resend_delay_sec: float,
        manual_otp: bool,
        headless: bool,
        virtual_device: bool,
        separate_profile: bool,
        incognito: bool,
        wait_otp_sec: float,
        screen_w: int,
        screen_h: int,
    ) -> None:
        while not run_stop_event.is_set():
            try:
                number = task_queue.get_nowait()
            except queue.Empty:
                break

            self._remove_number_from_input(number)
            self._log(f"[Device {index + 1}] Launching for {number}...", "INFO")
            self._update_virtual_device_card(index, number, "Booting Device...", None)
            driver: webdriver.Chrome | None = None
            try:
                proxy = self._get_next_proxy()
                accept_lang = resolve_accept_language(lang_choice, number, index)
                is_desktop_url = "www.facebook.com" in reg_url.lower()
                driver = self.engine.create_driver(
                    index=index,
                    thread_count=thread_count,
                    headless=headless,
                    separate_profile=separate_profile,
                    incognito=incognito,
                    proxy=proxy,
                    accept_lang=accept_lang,
                    screen_w=screen_w,
                    screen_h=screen_h,
                    mobile_virtual=(False if is_desktop_url else virtual_device),
                )
                with self.lock:
                    self.active_drivers.append(driver)
                if not headless:
                    self.root.after(200, lambda d=driver, idx=index: self._embed_chrome_into_slot(d, idx))

                otp_cb = self._request_manual_otp if manual_otp else None

                def _next_num_web(old_num: str, reason: str) -> str | None:
                    self._record_result(old_num, "UNKNOWN", reason, False)
                    self._log(f"[Device {index + 1}] {old_num} -> {reason}, switching number...", "WARN")
                    try:
                        nxt = task_queue.get_nowait()
                    except queue.Empty:
                        return None
                    task_queue.task_done()
                    self._remove_number_from_input(nxt)
                    self._update_virtual_device_card(index, nxt, "Switched Number...", None, "#20B2AA")
                    return nxt

                status, detail, otp_sent, pw_used, uid, cookie_str = self.engine.run_fb_create(
                    driver=driver,
                    reg_url=reg_url,
                    number=number,
                    stop_event=run_stop_event,
                    wait_after_otp_sec=wait_otp_sec,
                    custom_password=custom_password,
                    resend_count=resend_count,
                    resend_delay_sec=resend_delay_sec,
                    otp_provider=otp_cb,
                    on_otp_sent=self._save_confirm_number,
                    on_screen_update=self._update_virtual_device_card,
                    device_index=index,
                    on_log=self._log,
                    next_number_provider=_next_num_web,
                )
                if run_stop_event.is_set() or status == "STOPPED":
                    break
                badge = "#10B981" if status in ("FOUND", "APPROVED") else ("#F59E0B" if status == "BLOCKED" else "#F43F5E")
                self._update_virtual_device_card(index, number, f"{status}: {detail[:32]}", None, badge)
                if status == "APPROVED" and uid and cookie_str:
                    self._save_approved_cookie(uid, pw_used, cookie_str)
                self._record_result(number, status, detail, otp_sent)
                lbl = "SUCCESS" if status in ("FOUND", "APPROVED") else status
                lvl = "FOUND" if status in ("FOUND", "APPROVED") else ("WARN" if status == "BLOCKED" else "ERROR")
                self._log(f"[T{index + 1}] {number} -> {lbl}: {detail}", lvl)
            except Exception as exc:
                if run_stop_event.is_set():
                    break
                self._update_virtual_device_card(index, number, f"ERROR: {str(exc)[:28]}", None, "#F43F5E")
                self._record_result(number, "ERROR", str(exc)[:70], False)
                self._log(f"[T{index + 1}] {number} -> ERROR: {exc}", "ERROR")
            finally:
                if driver is not None:
                    self._quit_driver(driver)
                task_queue.task_done()

    def _quit_driver(self, driver: webdriver.Chrome) -> None:
        with self.lock:
            if driver in self.active_drivers:
                self.active_drivers.remove(driver)
        try:
            driver.quit()
        except Exception:
            pass
        self.engine.cleanup_driver_profile(driver)

    def _close_all_drivers(self) -> None:
        with self.lock:
            drivers = list(self.active_drivers)
            self.active_drivers.clear()
            procs = list(self._active_procs)
            self._active_procs.clear()
        for drv in drivers:
            def _q(d=drv) -> None:
                try:
                    d.quit()
                except Exception:
                    pass
            threading.Thread(target=_q, daemon=True).start()
        for prc in procs:
            try:
                if prc.poll() is None:
                    prc.kill()
            except Exception:
                pass

    def on_stop(self) -> None:
        self.stop_event.set()
        with self._otp_ui_lock:
            if self._current_otp_req is not None:
                self._current_otp_req[1].set()
                self._current_otp_req = None
        while True:
            try:
                req = self._otp_wait_queue.get_nowait()
                req[1].set()
            except queue.Empty:
                break
        self._set_otp_ui(False, "")
        self._set_running_state(False)
        self.status_lbl.configure(text="Stopped")
        self._log("Stopped by user.", "WARN")
        threading.Thread(target=self._close_all_drivers, daemon=True).start()

    def _show_tree_menu(self, event: tk.Event) -> None:
        row_id = self.tree.identify_row(event.y)
        if row_id:
            self.tree.selection_set(row_id)
            self.tree_menu.tk_popup(event.x_root, event.y_root)

    def _copy_selected_number(self) -> None:
        sel = self.tree.selection()
        if sel:
            vals = self.tree.item(sel[0], "values")
            if len(vals) >= 2:
                self.root.clipboard_clear()
                self.root.clipboard_append(str(vals[1]))

    def _copy_selected_row(self) -> None:
        sel = self.tree.selection()
        if sel:
            vals = self.tree.item(sel[0], "values")
            self.root.clipboard_clear()
            self.root.clipboard_append(" | ".join(str(v) for v in vals))

    def on_copy_found(self) -> None:
        with self.lock:
            found = [r[1] for r in self.results if r[2] == "FOUND"]
        if not found:
            messagebox.showinfo("Copy Found", "No FOUND numbers yet.")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append("\n".join(found))
        self._log(f"Copied {len(found)} FOUND number(s) to clipboard.", "INFO")

    def on_save_csv(self) -> None:
        with self.lock:
            rows = list(self.results)
        if not rows:
            messagebox.showinfo("Save CSV", "No results to save.")
            return
        path = filedialog.asksaveasfilename(
            title="Save Results CSV",
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
        )
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["#", "Phone Number", "Status", "Detail", "Time"])
            writer.writerows(rows)
        self._log(f"Saved CSV to {os.path.basename(path)}", "INFO")

    def on_save_found_txt(self) -> None:
        with self.lock:
            found = [r[1] for r in self.results if r[2] == "FOUND"]
        if not found:
            messagebox.showinfo("Save Found TXT", "No FOUND numbers to save.")
            return
        path = filedialog.asksaveasfilename(
            title="Save Found Numbers TXT",
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt")],
        )
        if not path:
            return
        Path(path).write_text("\n".join(found) + "\n", encoding="utf-8")
        self._log(f"Saved {len(found)} FOUND number(s) to {os.path.basename(path)}", "INFO")

    def on_clear_results(self) -> None:
        with self.lock:
            self.results.clear()
        self.tree.delete(*self.tree.get_children())
        self.kpi_otp.set_value(0)
        self.kpi_blocked.set_value(0)
        self.kpi_errors.set_value(0)
        self.progress.set(0)
        self.status_lbl.configure(text="Ready")

    def on_exit(self) -> None:
        self.stop_event.set()
        try:
            self.root.withdraw()
        except Exception:
            pass

        def _bg_cleanup() -> None:
            self._close_all_drivers()
            time.sleep(0.5)
            self.engine.cleanup_temp_profiles()

        threading.Thread(target=_bg_cleanup, daemon=False).start()
        try:
            self.root.destroy()
        except Exception:
            pass


def main() -> None:
    ctk.set_appearance_mode("Dark")
    ctk.set_default_color_theme("blue")
    root = ctk.CTk()
    FBWebCreateApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
