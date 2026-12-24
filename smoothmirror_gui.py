"""SmoothMirror — Futuristic Zero-Overhead USB Android Screen Mirroring Launcher."""

from __future__ import annotations

import json
import os
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Any, Optional

from core.adb_helper import (
    AdbDevice,
    VideoEncoder,
    discover_video_encoders,
    list_usb_devices,
)
from core.command_builder import (
    PRESETS,
    VALID_BUFFERS_MS,
    VALID_CODECS,
    VALID_HWDEC,
    VALID_RENDER_DRIVERS,
    MirrorOptions,
    build_scrcpy_args,
    export_all_presets,
    format_command_line,
)
from core.scrcpy_manager import (
    OFFICIAL_SCRCPY_RELEASES_URL,
    BinaryPaths,
    build_clean_env,
    locate_binaries,
)
from core.telemetry import FpsSample, ScrcpyProcessRunner


def _is_dir_writable(path: Path) -> bool:
    """Return True if the current user can create/write files in `path`."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent

if _is_dir_writable(APP_DIR):
    DATA_DIR = APP_DIR
else:
    DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SmoothMirror"
    DATA_DIR.mkdir(parents=True, exist_ok=True)

CONFIG_PATH = DATA_DIR / "config.json"
PRESETS_DIR = DATA_DIR / "presets"
RECORDINGS_DIR = DATA_DIR / "recordings"

# Futuristic Cyber-HUD Palette
BG_ROOT = "#070b14"
BG_PANEL = "#0e1525"
BG_ELEVATED = "#131d33"
BG_INPUT = "#16223b"
BORDER_SUBTLE = "#1e2e4a"
ACCENT_CYAN = "#00e5ff"
ACCENT_CYAN_DIM = "#0891b2"
ACCENT_GREEN = "#10b981"
ACCENT_AMBER = "#f59e0b"
ACCENT_RED = "#f43f5e"
TEXT_PRIMARY = "#e2e8f0"
TEXT_MUTED = "#7c91b0"


class ToolTip:
    """Lightweight hover tooltip for Tkinter widgets."""

    def __init__(self, widget: tk.Widget, text: str) -> None:
        self.widget = widget
        self.text = text
        self.tip_window: Optional[tk.Toplevel] = None
        widget.bind("<Enter>", self._show)
        widget.bind("<Leave>", self._hide)

    def _show(self, _event: tk.Event[Any]) -> None:
        if self.tip_window is not None:
            return
        x = self.widget.winfo_rootx() + 16
        y = self.widget.winfo_rooty() - 38
        self.tip_window = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        label = tk.Label(
            tw,
            text=self.text,
            justify=tk.LEFT,
            background="#0f172a",
            foreground=ACCENT_CYAN,
            relief=tk.SOLID,
            borderwidth=1,
            padx=8,
            pady=5,
            font=("Segoe UI", 9),
        )
        label.pack()

    def _hide(self, _event: tk.Event[Any]) -> None:
        if self.tip_window is not None:
            self.tip_window.destroy()
            self.tip_window = None


class SmoothMirrorApp:
    """Main Tkinter application for SmoothMirror."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("SmoothMirror // Universal USB 60-FPS Engine")
        self.root.geometry("880x740")
        self.root.minsize(800, 660)
        self.root.configure(bg=BG_ROOT)

        ico_path = APP_DIR / "assets" / "smoothmirror.ico"
        if ico_path.is_file():
            try:
                self.root.iconbitmap(default=str(ico_path))
            except tk.TclError:
                pass

        self._apply_futuristic_theme()

        self.config: dict[str, Any] = self._load_config()
        self.binaries: BinaryPaths = locate_binaries(
            custom_scrcpy_dir=self.config.get("scrcpy_dir") or None,
            project_root=APP_DIR,
        )
        self.devices: list[AdbDevice] = []
        self.encoders: list[VideoEncoder] = []
        self._encoder_label_to_name: dict[str, str] = {"Auto (scrcpy default)": ""}

        self.runner = ScrcpyProcessRunner(
            on_fps=lambda s: self.root.after(0, self._handle_fps_sample, s),
            on_log=lambda line: self.root.after(0, self._append_log, line),
            on_exit=lambda rc, hint: self.root.after(0, self._handle_process_exit, rc, hint),
        )

        self._init_vars()
        self._build_ui()
        self._update_binary_banner()
        self._refresh_devices_async()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _apply_futuristic_theme(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")

        self.root.option_add("*TCombobox*Listbox.background", BG_INPUT)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT_PRIMARY)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT_CYAN_DIM)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

        style.configure(".", background=BG_ROOT, foreground=TEXT_PRIMARY, font=("Segoe UI", 9))
        style.configure("TFrame", background=BG_ROOT)
        style.configure("Panel.TFrame", background=BG_PANEL)
        style.configure("Card.TFrame", background=BG_ELEVATED)

        style.configure("TLabel", background=BG_PANEL, foreground=TEXT_PRIMARY, font=("Segoe UI", 9))
        style.configure("Root.TLabel", background=BG_ROOT, foreground=TEXT_PRIMARY)
        style.configure("Muted.TLabel", background=BG_PANEL, foreground=TEXT_MUTED)
        style.configure(
            "HudTitle.TLabel",
            background=BG_ROOT,
            foreground=ACCENT_CYAN,
            font=("Segoe UI", 14, "bold"),
        )
        style.configure(
            "HudSub.TLabel",
            background=BG_ROOT,
            foreground=TEXT_MUTED,
            font=("Consolas", 8),
        )

        style.configure(
            "TLabelframe",
            background=BG_PANEL,
            bordercolor=BORDER_SUBTLE,
            darkcolor=BORDER_SUBTLE,
            lightcolor=BORDER_SUBTLE,
            relief="solid",
            borderwidth=1,
        )
        style.configure(
            "TLabelframe.Label",
            background=BG_PANEL,
            foreground=ACCENT_CYAN,
            font=("Segoe UI", 9, "bold"),
        )

        style.configure(
            "TNotebook",
            background=BG_ROOT,
            borderwidth=0,
            tabmargins=[2, 4, 2, 0],
        )
        style.configure(
            "TNotebook.Tab",
            background=BG_ELEVATED,
            foreground=TEXT_MUTED,
            padding=[14, 6],
            borderwidth=0,
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", BG_PANEL), ("active", BG_INPUT)],
            foreground=[("selected", ACCENT_CYAN), ("active", TEXT_PRIMARY)],
        )

        style.configure(
            "TButton",
            background=BG_INPUT,
            foreground=TEXT_PRIMARY,
            bordercolor=BORDER_SUBTLE,
            lightcolor=BORDER_SUBTLE,
            darkcolor=BORDER_SUBTLE,
            padding=[10, 5],
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "TButton",
            background=[("active", "#1e3357"), ("disabled", BG_PANEL)],
            foreground=[("disabled", TEXT_MUTED)],
        )

        style.configure(
            "Primary.TButton",
            background=ACCENT_CYAN,
            foreground="#04101f",
            bordercolor=ACCENT_CYAN,
            padding=[14, 6],
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Primary.TButton",
            background=[("active", "#5ef0ff"), ("disabled", "#153647")],
            foreground=[("disabled", "#4b697d")],
        )

        style.configure(
            "Danger.TButton",
            background=ACCENT_RED,
            foreground="#ffffff",
            bordercolor=ACCENT_RED,
            padding=[12, 6],
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Danger.TButton",
            background=[("active", "#fb7185"), ("disabled", "#381824")],
            foreground=[("disabled", "#7a4a5b")],
        )

        style.configure(
            "TCombobox",
            fieldbackground=BG_INPUT,
            background=BG_ELEVATED,
            foreground=TEXT_PRIMARY,
            arrowcolor=ACCENT_CYAN,
            bordercolor=BORDER_SUBTLE,
            lightcolor=BORDER_SUBTLE,
            darkcolor=BORDER_SUBTLE,
            padding=4,
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", BG_INPUT), ("disabled", BG_PANEL)],
            foreground=[("readonly", TEXT_PRIMARY), ("disabled", TEXT_MUTED)],
        )

        style.configure(
            "TRadiobutton",
            background=BG_PANEL,
            foreground=TEXT_PRIMARY,
            indicatorcolor=BG_INPUT,
            font=("Segoe UI", 9),
        )
        style.map(
            "TRadiobutton",
            background=[("active", BG_PANEL)],
            indicatorcolor=[("selected", ACCENT_CYAN)],
        )

        style.configure(
            "TCheckbutton",
            background=BG_PANEL,
            foreground=TEXT_PRIMARY,
            indicatorcolor=BG_INPUT,
            font=("Segoe UI", 9),
        )
        style.map(
            "TCheckbutton",
            background=[("active", BG_PANEL)],
            indicatorcolor=[("selected", ACCENT_CYAN)],
        )

        style.configure(
            "Horizontal.TScale",
            background=BG_PANEL,
            troughcolor=BG_INPUT,
            bordercolor=BORDER_SUBTLE,
        )

    def _load_config(self) -> dict[str, Any]:
        defaults: dict[str, Any] = {
            "install_dir": str(APP_DIR),
            "scrcpy_dir": "",
            "preset": "720p60",
            "custom_bitrate_enabled": False,
            "custom_bitrate_mbps": 8,
            "codec": "h264",
            "hwdec": "auto",
            "video_buffer_ms": 33,
            "render_driver": "default",
            "keyframe_recovery": False,
            "no_audio": False,
            "turn_screen_off": False,
            "stay_awake": True,
            "power_off_on_close": False,
            "always_on_top": False,
            "record_mkv": False,
            "device_encoders": {},
        }
        if CONFIG_PATH.is_file():
            try:
                loaded = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    defaults.update(loaded)
            except (OSError, json.JSONDecodeError):
                pass
        return defaults

    def _save_config(self) -> None:
        self.config["install_dir"] = str(APP_DIR)
        self.config["preset"] = self.preset_var.get()
        self.config["custom_bitrate_enabled"] = self.custom_bitrate_var.get()
        self.config["custom_bitrate_mbps"] = int(self.bitrate_var.get())
        self.config["codec"] = self.codec_var.get()
        self.config["hwdec"] = self.hwdec_var.get()
        self.config["video_buffer_ms"] = int(self.buffer_var.get())
        self.config["render_driver"] = self.driver_var.get()
        self.config["keyframe_recovery"] = self.keyframe_var.get()
        self.config["no_audio"] = self.no_audio_var.get()
        self.config["turn_screen_off"] = self.turn_screen_off_var.get()
        self.config["stay_awake"] = self.stay_awake_var.get()
        self.config["power_off_on_close"] = self.power_off_on_close_var.get()
        self.config["always_on_top"] = self.always_on_top_var.get()
        self.config["record_mkv"] = self.record_mkv_var.get()

        serial = self._selected_serial()
        enc_name = self._selected_encoder_name()
        if serial and enc_name:
            device_encoders = self.config.setdefault("device_encoders", {})
            if isinstance(device_encoders, dict):
                device_encoders[serial] = enc_name

        try:
            CONFIG_PATH.write_text(json.dumps(self.config, indent=2), encoding="utf-8")
        except OSError:
            pass

    def _init_vars(self) -> None:
        self.binary_status_var = tk.StringVar(value="SCANNING SCRCPY & ADB...")
        self.device_var = tk.StringVar(value="")
        self.device_warning_var = tk.StringVar(value="")

        self.preset_var = tk.StringVar(value=str(self.config.get("preset", "720p60")))
        self.custom_bitrate_var = tk.BooleanVar(
            value=bool(self.config.get("custom_bitrate_enabled", False))
        )
        self.bitrate_var = tk.IntVar(value=int(self.config.get("custom_bitrate_mbps", 8)))
        self.bitrate_label_var = tk.StringVar(value=f"{self.bitrate_var.get()}M")

        self.codec_var = tk.StringVar(value=str(self.config.get("codec", "h264")))
        self.encoder_var = tk.StringVar(value="Auto (scrcpy default)")
        self.hwdec_var = tk.StringVar(value=str(self.config.get("hwdec", "auto")))
        self.buffer_var = tk.StringVar(value=str(self.config.get("video_buffer_ms", 33)))
        self.driver_var = tk.StringVar(value=str(self.config.get("render_driver", "default")))
        self.keyframe_var = tk.BooleanVar(
            value=bool(self.config.get("keyframe_recovery", False))
        )

        self.no_audio_var = tk.BooleanVar(value=bool(self.config.get("no_audio", False)))
        self.turn_screen_off_var = tk.BooleanVar(
            value=bool(self.config.get("turn_screen_off", False))
        )
        self.stay_awake_var = tk.BooleanVar(value=bool(self.config.get("stay_awake", True)))
        self.power_off_on_close_var = tk.BooleanVar(
            value=bool(self.config.get("power_off_on_close", False))
        )
        self.always_on_top_var = tk.BooleanVar(
            value=bool(self.config.get("always_on_top", False))
        )
        self.record_mkv_var = tk.BooleanVar(value=bool(self.config.get("record_mkv", False)))

        self.fps_status_var = tk.StringVar(value="--")
        self.skipped_status_var = tk.StringVar(value="0")
        self.pipeline_status_var = tk.StringVar(value="IDLE")
        self.usb_status_var = tk.StringVar(value="POLLING...")

    def _build_ui(self) -> None:
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill=tk.BOTH, expand=True)

        # Futuristic HUD Header
        header = ttk.Frame(main)
        header.pack(fill=tk.X, pady=(0, 10))

        left_hud = ttk.Frame(header)
        left_hud.pack(side=tk.LEFT)

        self.status_led = tk.Canvas(
            left_hud, width=14, height=14, bg=BG_ROOT, highlightthickness=0
        )
        self.status_led.pack(side=tk.LEFT, padx=(0, 8), pady=2)
        self._led_id = self.status_led.create_oval(2, 2, 12, 12, fill=ACCENT_CYAN, outline="")

        title_stack = ttk.Frame(left_hud)
        title_stack.pack(side=tk.LEFT)
        ttk.Label(title_stack, text="SMOOTHMIRROR", style="HudTitle.TLabel").pack(anchor=tk.W)
        ttk.Label(
            title_stack,
            text="USB 60-FPS NATIVE ENGINE // ZERO-OVERHEAD LAUNCHER",
            style="HudSub.TLabel",
        ).pack(anchor=tk.W)

        right_hud = ttk.Frame(header)
        right_hud.pack(side=tk.RIGHT)
        ttk.Button(right_hud, text="About", command=self._open_about).pack(
            side=tk.RIGHT, padx=(5, 0)
        )
        ttk.Button(
            right_hud,
            text="Buy Me a Coffee",
            command=lambda: webbrowser.open("https://paypal.me/jmaposaga22"),
        ).pack(side=tk.RIGHT, padx=(5, 0))
        ttk.Button(right_hud, text="OBS / TikTok Tips", command=self._open_streaming_tips).pack(
            side=tk.RIGHT, padx=(5, 0)
        )
        ttk.Button(right_hud, text="Releases", command=self._open_releases).pack(
            side=tk.RIGHT, padx=(5, 0)
        )
        ttk.Button(right_hud, text="Browse scrcpy...", command=self._browse_scrcpy_dir).pack(
            side=tk.RIGHT
        )

        # Binary Environment Strip
        bin_bar = tk.Frame(main, bg=BG_PANEL, highlightbackground=BORDER_SUBTLE, highlightthickness=1)
        bin_bar.pack(fill=tk.X, pady=(0, 8))
        self.binary_label = tk.Label(
            bin_bar,
            textvariable=self.binary_status_var,
            bg=BG_PANEL,
            fg=ACCENT_GREEN,
            font=("Consolas", 9),
            anchor=tk.W,
            padx=10,
            pady=5,
        )
        self.binary_label.pack(fill=tk.X)

        # USB Device Selector
        dev_frame = ttk.LabelFrame(main, text="  USB TARGET // ADB OVER USB  ", padding=8)
        dev_frame.pack(fill=tk.X, pady=(0, 8))

        dev_row = ttk.Frame(dev_frame, style="Panel.TFrame")
        dev_row.pack(fill=tk.X)

        self.device_combo = ttk.Combobox(
            dev_row, textvariable=self.device_var, state="readonly", width=52
        )
        self.device_combo.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        self.device_combo.bind("<<ComboboxSelected>>", self._on_device_selected)

        ttk.Button(dev_row, text="Refresh USB", command=self._refresh_devices_async).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        ttk.Button(dev_row, text="Discover Encoders", command=self._discover_encoders_async).pack(
            side=tk.LEFT
        )

        self.device_warning_label = tk.Label(
            dev_frame,
            textvariable=self.device_warning_var,
            bg=BG_PANEL,
            fg=ACCENT_AMBER,
            font=("Segoe UI", 9),
            anchor=tk.W,
        )
        self.device_warning_label.pack(fill=tk.X, pady=(4, 0))

        # Tabs
        notebook = ttk.Notebook(main)
        notebook.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        mirror_tab = ttk.Frame(notebook, style="Panel.TFrame", padding=10)
        trouble_tab = ttk.Frame(notebook, style="Panel.TFrame", padding=10)
        notebook.add(mirror_tab, text="MIRROR & ENGINE")
        notebook.add(trouble_tab, text="USB & ANDROID CHECKLIST")

        self._build_mirror_tab(mirror_tab)
        self._build_troubleshooting_tab(trouble_tab)

        # Bottom Telemetry HUD Bar
        hud_bar = tk.Frame(main, bg=BG_ROOT)
        hud_bar.pack(fill=tk.X)

        fps_card = self._make_hud_card(hud_bar, "LIVE FPS", self.fps_status_var, ACCENT_CYAN, width=14)
        fps_card.pack(side=tk.LEFT, padx=(0, 6))
        ToolTip(
            fps_card,
            "Static screens emit fewer frames (variable frame rate);\n"
            "judge smoothness during scrolling or gameplay.",
        )

        self.skipped_card = self._make_hud_card(
            hud_bar, "SKIPPED", self.skipped_status_var, TEXT_PRIMARY, width=12
        )
        self.skipped_card.pack(side=tk.LEFT, padx=(0, 6))

        pipe_card = self._make_hud_card(
            hud_bar, "ACTIVE PIPELINE", self.pipeline_status_var, TEXT_PRIMARY, expand=True
        )
        pipe_card.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))

        usb_card = self._make_hud_card(
            hud_bar, "USB LINK", self.usb_status_var, ACCENT_GREEN, width=22
        )
        usb_card.pack(side=tk.RIGHT)

    def _make_hud_card(
        self,
        parent: tk.Widget,
        title: str,
        var: tk.StringVar,
        value_color: str,
        width: Optional[int] = None,
        expand: bool = False,
    ) -> tk.Frame:
        card = tk.Frame(
            parent,
            bg=BG_PANEL,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            padx=10,
            pady=5,
        )
        tk.Label(
            card,
            text=title,
            bg=BG_PANEL,
            fg=TEXT_MUTED,
            font=("Consolas", 7, "bold"),
            anchor=tk.W,
        ).pack(fill=tk.X)
        lbl = tk.Label(
            card,
            textvariable=var,
            bg=BG_PANEL,
            fg=value_color,
            font=("Consolas", 10, "bold"),
            anchor=tk.W,
        )
        if width is not None and not expand:
            lbl.configure(width=width)
        lbl.pack(fill=tk.X)
        return card

    def _build_mirror_tab(self, parent: ttk.Frame) -> None:
        # Resolution & 60 FPS Presets
        preset_frame = ttk.LabelFrame(parent, text="  RESOLUTION & 60 FPS PROFILE  ", padding=8)
        preset_frame.pack(fill=tk.X, pady=(0, 8))

        preset_row = ttk.Frame(preset_frame, style="Panel.TFrame")
        preset_row.pack(fill=tk.X)
        for key in ("360p60", "720p60", "1080p60"):
            ttk.Radiobutton(
                preset_row,
                text=str(PRESETS[key]["label"]),
                value=key,
                variable=self.preset_var,
                command=self._on_preset_changed,
            ).pack(side=tk.LEFT, padx=(0, 14))

        bitrate_row = ttk.Frame(preset_frame, style="Panel.TFrame")
        bitrate_row.pack(fill=tk.X, pady=(6, 0))
        ttk.Checkbutton(
            bitrate_row,
            text="Custom Bitrate Override:",
            variable=self.custom_bitrate_var,
            command=self._on_bitrate_toggle,
        ).pack(side=tk.LEFT)
        self.bitrate_scale = ttk.Scale(
            bitrate_row,
            from_=2,
            to=24,
            orient=tk.HORIZONTAL,
            variable=self.bitrate_var,
            command=self._on_bitrate_slide,
        )
        self.bitrate_scale.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)
        tk.Label(
            bitrate_row,
            textvariable=self.bitrate_label_var,
            bg=BG_PANEL,
            fg=ACCENT_CYAN,
            font=("Consolas", 10, "bold"),
            width=4,
        ).pack(side=tk.LEFT)
        self._on_bitrate_toggle()

        # Anti-Frame-Drop Engine Controls
        engine_frame = ttk.LabelFrame(parent, text="  ANTI-FRAME-DROP ENGINE  ", padding=8)
        engine_frame.pack(fill=tk.X, pady=(0, 8))
        engine_frame.columnconfigure(1, weight=1)
        engine_frame.columnconfigure(3, weight=1)

        ttk.Label(engine_frame, text="Codec:").grid(row=0, column=0, sticky=tk.W, padx=(0, 6), pady=3)
        codec_combo = ttk.Combobox(
            engine_frame,
            textvariable=self.codec_var,
            values=list(VALID_CODECS),
            state="readonly",
            width=12,
        )
        codec_combo.grid(row=0, column=1, sticky=tk.EW, padx=(0, 12), pady=3)
        codec_combo.bind("<<ComboboxSelected>>", lambda _e: self._populate_encoder_dropdown())

        ttk.Label(engine_frame, text="Video Encoder:").grid(
            row=0, column=2, sticky=tk.W, padx=(0, 6), pady=3
        )
        self.encoder_combo = ttk.Combobox(
            engine_frame,
            textvariable=self.encoder_var,
            values=["Auto (scrcpy default)"],
            state="readonly",
            width=30,
        )
        self.encoder_combo.grid(row=0, column=3, sticky=tk.EW, pady=3)

        ttk.Label(engine_frame, text="Host Decoding (--hwdec):").grid(
            row=1, column=0, sticky=tk.W, padx=(0, 6), pady=3
        )
        self.hwdec_combo = ttk.Combobox(
            engine_frame,
            textvariable=self.hwdec_var,
            values=list(VALID_HWDEC),
            state="readonly",
            width=12,
        )
        self.hwdec_combo.grid(row=1, column=1, sticky=tk.EW, padx=(0, 12), pady=3)

        ttk.Label(engine_frame, text="Video Buffer (ms):").grid(
            row=1, column=2, sticky=tk.W, padx=(0, 6), pady=3
        )
        ttk.Combobox(
            engine_frame,
            textvariable=self.buffer_var,
            values=[str(b) for b in VALID_BUFFERS_MS],
            state="readonly",
            width=12,
        ).grid(row=1, column=3, sticky=tk.EW, pady=3)

        ttk.Label(engine_frame, text="Render Driver:").grid(
            row=2, column=0, sticky=tk.W, padx=(0, 6), pady=3
        )
        ttk.Combobox(
            engine_frame,
            textvariable=self.driver_var,
            values=list(VALID_RENDER_DRIVERS),
            state="readonly",
            width=12,
        ).grid(row=2, column=1, sticky=tk.EW, padx=(0, 12), pady=3)

        ttk.Checkbutton(
            engine_frame,
            text="Keyframe Recovery (i-frame-interval=1)",
            variable=self.keyframe_var,
        ).grid(row=2, column=2, columnspan=2, sticky=tk.W, pady=3)

        # Stability, Thermal & Recording Options
        stab_frame = ttk.LabelFrame(parent, text="  STABILITY, THERMAL & RECORDING  ", padding=8)
        stab_frame.pack(fill=tk.X, pady=(0, 8))

        opts_grid = ttk.Frame(stab_frame, style="Panel.TFrame")
        opts_grid.pack(fill=tk.X)
        ttk.Checkbutton(opts_grid, text="Disable Audio (--no-audio)", variable=self.no_audio_var).grid(
            row=0, column=0, sticky=tk.W, padx=(0, 16), pady=2
        )
        ttk.Checkbutton(
            opts_grid, text="Turn Phone Screen Off (--turn-screen-off)", variable=self.turn_screen_off_var
        ).grid(row=0, column=1, sticky=tk.W, padx=(0, 16), pady=2)
        ttk.Checkbutton(opts_grid, text="Stay Awake (--stay-awake)", variable=self.stay_awake_var).grid(
            row=0, column=2, sticky=tk.W, pady=2
        )
        ttk.Checkbutton(
            opts_grid, text="Power Off Screen on Close", variable=self.power_off_on_close_var
        ).grid(row=1, column=0, sticky=tk.W, padx=(0, 16), pady=2)
        ttk.Checkbutton(opts_grid, text="Always on Top", variable=self.always_on_top_var).grid(
            row=1, column=1, sticky=tk.W, padx=(0, 16), pady=2
        )
        ttk.Checkbutton(
            opts_grid, text="Record to MKV (crash-safe)", variable=self.record_mkv_var
        ).grid(row=1, column=2, sticky=tk.W, pady=2)

        # Action Buttons
        btn_row = ttk.Frame(parent, style="Panel.TFrame")
        btn_row.pack(fill=tk.X, pady=(0, 8))

        self.start_btn = ttk.Button(
            btn_row,
            text="▶  START MIRRORING",
            style="Primary.TButton",
            command=self._start_mirroring,
        )
        self.start_btn.pack(side=tk.LEFT, padx=(0, 8))

        self.stop_btn = ttk.Button(
            btn_row,
            text="■  STOP",
            style="Danger.TButton",
            command=self._stop_mirroring,
            state=tk.DISABLED,
        )
        self.stop_btn.pack(side=tk.LEFT, padx=(0, 14))

        ttk.Button(btn_row, text="Copy Exact Command", command=self._copy_command).pack(
            side=tk.LEFT, padx=(0, 6)
        )
        ttk.Button(btn_row, text="Export .BAT Presets", command=self._export_presets).pack(
            side=tk.LEFT
        )

        # Status / Telemetry Log
        log_frame = ttk.LabelFrame(parent, text="  TELEMETRY CONSOLE & DIAGNOSTICS  ", padding=6)
        log_frame.pack(fill=tk.BOTH, expand=True)
        self.log_text = scrolledtext.ScrolledText(
            log_frame,
            height=7,
            state=tk.DISABLED,
            bg="#060a12",
            fg="#93c5fd",
            insertbackground=ACCENT_CYAN,
            relief=tk.FLAT,
            font=("Consolas", 9),
            wrap=tk.WORD,
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

    def _build_troubleshooting_tab(self, parent: ttk.Frame) -> None:
        checklist = (
            "SMOOTHMIRROR // UNIVERSAL ANDROID USB & ANTI-FRAME-DROP CHECKLIST\n"
            "===================================================================\n\n"
            "1. ENABLE USB DEBUGGING (ANY ANDROID DEVICE)\n"
            "   - Settings -> About phone -> Tap 'Build number' (or version) 7 times.\n"
            "   - Open Developer options -> Enable 'USB debugging'.\n"
            "   - Set USB mode to 'File Transfer / MTP' and accept 'Allow USB debugging?'.\n\n"
            "2. DIRECT USB PORT & DATA CABLE\n"
            "   - Plug directly into a motherboard or laptop USB port.\n"
            "   - Avoid unpowered USB hubs, front-panel extensions, or charge-only cables.\n\n"
            "3. SINGLE ADB BINARY RULE\n"
            "   - SmoothMirror pins the ADB environment variable to scrcpy's bundled adb.exe.\n"
            "   - Avoid running other Android tools with a different adb.exe version at the same time,\n"
            "     as ADB server restarts cause USB disconnects and frame drops.\n\n"
            "4. IF INPUT IS BLOCKED OR FRAMES SKIP\n"
            "   - If touch/mouse control fails (INJECT_EVENTS), some Android skins add an extra\n"
            "     Developer options toggle (e.g. 'Disable permission monitoring' or\n"
            "     'USB debugging (Security settings)'). Enable it and reboot once.\n"
            "   - Set Video Buffer (--video-buffer) to 33 ms (or 50 ms on noisy USB ports).\n"
            "   - Switch Host Decoding (--hwdec) to 'disabled' or test 'opengl' / 'direct3d'.\n"
            "   - Click 'Discover Encoders' and select a hardware (HW) encoder.\n"
        )
        text = scrolledtext.ScrolledText(
            parent,
            bg="#060a12",
            fg=TEXT_PRIMARY,
            relief=tk.FLAT,
            font=("Consolas", 9),
            wrap=tk.WORD,
        )
        text.insert(tk.END, checklist)
        text.configure(state=tk.DISABLED)
        text.pack(fill=tk.BOTH, expand=True)

    def _open_streaming_tips(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("TikTok Live & OBS Studio — Best Performance Tips")
        win.resizable(False, False)
        win.configure(bg=BG_PANEL)
        win.transient(self.root)
        win.grab_set()

        frame = tk.Frame(win, bg=BG_PANEL, padx=20, pady=16)
        frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            frame,
            text="TIKTOK LIVE & OBS STUDIO // BEST PERFORMANCE TIPS",
            bg=BG_PANEL,
            fg=ACCENT_CYAN,
            font=("Segoe UI", 12, "bold"),
            anchor=tk.W,
        ).pack(anchor=tk.W, pady=(0, 10))

        tips_text = (
            "1. CAPTURE SOURCE IN OBS / TIKTOK LIVE STUDIO\n"
            "   - Add a 'Window Capture' source and select the 'SmoothMirror - <Device>' window.\n"
            "   - Keep SmoothMirror on screen (do not minimize it, or Windows pauses rendering).\n\n"
            "2. 60 FPS CAP & RESOLUTION (1080p vs 720p)\n"
            "   - TikTok Live and OBS default to a 60 FPS cap, so SmoothMirror's 60 FPS lock\n"
            "     matches your stream output cleanly.\n"
            "   - 1080p @ 60 FPS (14M) gives the clearest, sharpest stream (tested on\n"
            "     POCO X6 Pro / Android 14 with CODM & Mobile Legends at 1080p 60 FPS).\n"
            "   - If your device or PC lags, switch to 720p @ 60 FPS (8M).\n\n"
            "3. ZERO-STUTTER ENGINE SETTINGS\n"
            "   - Click 'Discover Encoders' and pick a hardware (HW) encoder.\n"
            "   - Set Video Buffer to 33 ms (or 50 ms on noisy USB ports).\n"
            "   - Enable 'Stay Awake' and 'Turn Phone Screen Off' (if not touching phone)\n"
            "     to reduce phone heat and FPS throttling during long streams."
        )
        tk.Label(
            frame,
            text=tips_text,
            bg=BG_PANEL,
            fg=TEXT_PRIMARY,
            justify=tk.LEFT,
            anchor=tk.W,
            font=("Consolas", 9),
        ).pack(anchor=tk.W, fill=tk.X, pady=(0, 14))

        btns = tk.Frame(frame, bg=BG_PANEL)
        btns.pack(fill=tk.X)
        ttk.Button(btns, text="Close", style="Primary.TButton", command=win.destroy).pack(
            side=tk.RIGHT
        )

    def _open_about(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("About SmoothMirror")
        win.geometry("510x320")
        win.resizable(False, False)
        win.configure(bg=BG_PANEL)
        win.transient(self.root)
        win.grab_set()

        frame = tk.Frame(win, bg=BG_PANEL, padx=18, pady=16)
        frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            frame,
            text="SMOOTHMIRROR",
            bg=BG_PANEL,
            fg=ACCENT_CYAN,
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor=tk.W)
        tk.Label(
            frame,
            text="Universal Zero-Overhead USB Android Screen Mirroring Launcher",
            bg=BG_PANEL,
            fg=TEXT_MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor=tk.W, pady=(0, 10))

        credits_text = (
            "Author / Publisher: Ezdeath26\n"
            "Repository: https://github.com/Ezdeath26/smoothmirror\n"
            "Support (PayPal): https://paypal.me/jmaposaga22\n\n"
            "Powered by scrcpy:\n"
            "Special thanks to Romain Vimont (rom1v) and Genymobile,\n"
            "creators of scrcpy (https://github.com/Genymobile/scrcpy),\n"
            "which handles all video decoding, rendering, audio, and\n"
            "USB input control natively."
        )
        tk.Label(
            frame,
            text=credits_text,
            bg=BG_PANEL,
            fg=TEXT_PRIMARY,
            justify=tk.LEFT,
            font=("Segoe UI", 9),
        ).pack(anchor=tk.W, pady=(0, 14))

        btns = tk.Frame(frame, bg=BG_PANEL)
        btns.pack(fill=tk.X)
        ttk.Button(
            btns,
            text="Buy Me a Coffee (PayPal)",
            style="Primary.TButton",
            command=lambda: webbrowser.open("https://paypal.me/jmaposaga22"),
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            btns,
            text="SmoothMirror GitHub",
            command=lambda: webbrowser.open("https://github.com/Ezdeath26/smoothmirror"),
        ).pack(side=tk.LEFT, padx=(0, 8))
        ttk.Button(
            btns,
            text="scrcpy GitHub",
            command=lambda: webbrowser.open("https://github.com/Genymobile/scrcpy"),
        ).pack(side=tk.LEFT)
        ttk.Button(btns, text="Close", command=win.destroy).pack(side=tk.RIGHT)

    def _open_releases(self) -> None:
        webbrowser.open(OFFICIAL_SCRCPY_RELEASES_URL)

    def _browse_scrcpy_dir(self) -> None:
        chosen = filedialog.askdirectory(title="Select folder containing scrcpy.exe & adb.exe")
        if not chosen:
            return
        self.config["scrcpy_dir"] = chosen
        self.binaries = locate_binaries(custom_scrcpy_dir=chosen, project_root=APP_DIR)
        self._save_config()
        self._update_binary_banner()
        self._refresh_devices_async()

    def _update_binary_banner(self) -> None:
        if self.binaries.is_ready:
            ver = str(self.binaries.version) if self.binaries.version else "unknown"
            note = ""
            if self.binaries.version and not self.binaries.version.supports_hwdec:
                note = " [v4.x: --hwdec omitted]"
                self.hwdec_combo.configure(state=tk.DISABLED)
            else:
                self.hwdec_combo.configure(state="readonly")
            self.binary_status_var.set(
                f"ONLINE // scrcpy v{ver}{note}  |  ADB: {self.binaries.adb_exe}"
            )
            self.binary_label.configure(fg=ACCENT_GREEN)
        else:
            self.binary_status_var.set(
                "OFFLINE // scrcpy.exe / adb.exe NOT FOUND — Download official v5.1+ from GitHub Releases"
            )
            self.binary_label.configure(fg=ACCENT_RED)

    def _on_preset_changed(self) -> None:
        key = self.preset_var.get()
        if not self.custom_bitrate_var.get():
            default_mbps = int(str(PRESETS[key]["bitrate"]).rstrip("M"))
            self.bitrate_var.set(default_mbps)
            self.bitrate_label_var.set(f"{default_mbps}M")

    def _on_bitrate_toggle(self) -> None:
        state = tk.NORMAL if self.custom_bitrate_var.get() else tk.DISABLED
        self.bitrate_scale.configure(state=state)
        self.bitrate_label_var.set(f"{int(self.bitrate_var.get())}M")

    def _on_bitrate_slide(self, _val: str) -> None:
        self.bitrate_label_var.set(f"{int(self.bitrate_var.get())}M")

    def _selected_device(self) -> Optional[AdbDevice]:
        label = self.device_var.get()
        for dev in self.devices:
            if dev.display_label == label:
                return dev
        return None

    def _selected_serial(self) -> str:
        dev = self._selected_device()
        return dev.serial if dev else ""

    def _selected_encoder_name(self) -> str:
        return self._encoder_label_to_name.get(self.encoder_var.get(), "")

    def _refresh_devices_async(self) -> None:
        self.usb_status_var.set("POLLING...")

        def worker() -> None:
            devices, err = list_usb_devices(self.binaries.adb_exe)
            self.root.after(0, self._apply_device_list, devices, err)

        threading.Thread(target=worker, daemon=True).start()

    def _apply_device_list(self, devices: list[AdbDevice], err: Optional[str]) -> None:
        self.devices = devices
        if err:
            self.device_combo.configure(values=[])
            self.device_var.set("")
            self.device_warning_var.set(err)
            self.usb_status_var.set("ERROR")
            return

        if not devices:
            self.device_combo.configure(values=[])
            self.device_var.set("")
            self.device_warning_var.set(
                "No USB Android device detected. Plug in USB cable with USB Debugging enabled."
            )
            self.usb_status_var.set("NO DEVICE")
            return

        labels = [d.display_label for d in devices]
        self.device_combo.configure(values=labels)
        if self.device_var.get() not in labels:
            self.device_var.set(labels[0])
        self._on_device_selected()

    def _on_device_selected(self, _event: Optional[tk.Event[Any]] = None) -> None:
        dev = self._selected_device()
        if dev is None:
            return
        if dev.status == "unauthorized":
            self.device_warning_var.set(
                "Device is UNAUTHORIZED: Unlock phone and tap 'Allow USB debugging' on the RSA prompt."
            )
            self.usb_status_var.set("UNAUTHORIZED")
        elif dev.status == "offline":
            self.device_warning_var.set(
                "Device is OFFLINE: Reconnect USB cable or toggle USB Debugging off/on."
            )
            self.usb_status_var.set("OFFLINE")
        else:
            self.device_warning_var.set("")
            self.usb_status_var.set(f"{dev.model} (READY)")

        cached = self.config.get("device_encoders", {}).get(dev.serial, "")
        if cached:
            self._populate_encoder_dropdown(preferred_name=cached)
        if dev.is_authorized:
            self._discover_encoders_async()

    def _discover_encoders_async(self) -> None:
        dev = self._selected_device()
        if dev is None or not dev.is_authorized:
            return
        serial = dev.serial
        self._append_log(f"Discovering hardware encoders for {serial}...")

        def worker() -> None:
            encoders, err = discover_video_encoders(
                self.binaries.scrcpy_exe, self.binaries.adb_exe, serial
            )
            self.root.after(0, self._apply_encoders, serial, encoders, err)

        threading.Thread(target=worker, daemon=True).start()

    def _apply_encoders(
        self, serial: str, encoders: list[VideoEncoder], err: Optional[str]
    ) -> None:
        if err:
            self._append_log(f"Encoder discovery note: {err}")
            return
        self.encoders = encoders
        cached = self.config.get("device_encoders", {}).get(serial, "")
        self._populate_encoder_dropdown(preferred_name=cached)
        hw_count = sum(1 for e in encoders if e.is_hardware)
        self._append_log(f"Found {len(encoders)} video encoders ({hw_count} hardware).")

    def _populate_encoder_dropdown(self, preferred_name: str = "") -> None:
        codec = self.codec_var.get()
        matching = [e for e in self.encoders if e.codec == codec]
        if not matching:
            matching = list(self.encoders)

        self._encoder_label_to_name = {"Auto (scrcpy default)": ""}
        labels = ["Auto (scrcpy default)"]
        selected_label = labels[0]

        for enc in matching:
            lbl = enc.display_label
            self._encoder_label_to_name[lbl] = enc.name
            labels.append(lbl)
            if preferred_name and enc.name == preferred_name:
                selected_label = lbl

        if not preferred_name and matching and matching[0].is_hardware:
            selected_label = matching[0].display_label

        self.encoder_combo.configure(values=labels)
        self.encoder_var.set(selected_label)

    def _current_options(self) -> MirrorOptions:
        dev = self._selected_device()
        supports_hwdec = (
            self.binaries.version.supports_hwdec if self.binaries.version else True
        )
        return MirrorOptions(
            preset_key=self.preset_var.get(),
            serial=dev.serial if dev else "",
            device_model=dev.model if dev else "USB",
            bitrate_mbps=int(self.bitrate_var.get()) if self.custom_bitrate_var.get() else None,
            codec=self.codec_var.get(),
            video_encoder=self._selected_encoder_name(),
            hwdec=self.hwdec_var.get(),
            video_buffer_ms=int(self.buffer_var.get()),
            render_driver=self.driver_var.get(),
            keyframe_recovery=self.keyframe_var.get(),
            no_audio=self.no_audio_var.get(),
            turn_screen_off=self.turn_screen_off_var.get(),
            stay_awake=self.stay_awake_var.get(),
            power_off_on_close=self.power_off_on_close_var.get(),
            always_on_top=self.always_on_top_var.get(),
            record_mkv=self.record_mkv_var.get(),
            recordings_dir=str(RECORDINGS_DIR),
            supports_hwdec=supports_hwdec,
        )

    def _start_mirroring(self) -> None:
        if not self.binaries.is_ready or self.binaries.scrcpy_exe is None:
            messagebox.showerror(
                "scrcpy Not Found",
                f"scrcpy.exe / adb.exe not found.\n\nDownload official scrcpy v5.1+ from:\n{OFFICIAL_SCRCPY_RELEASES_URL}",
            )
            return

        dev = self._selected_device()
        if dev is None:
            messagebox.showwarning("No USB Device", "Please plug in a USB device and click Refresh USB.")
            return
        if not dev.is_authorized:
            messagebox.showwarning(
                "Device Not Ready",
                f"Device {dev.serial} is '{dev.status}'. Unlock your phone and accept the RSA USB debugging prompt.",
            )
            return

        opts = self._current_options()
        if opts.record_mkv:
            RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)

        args = build_scrcpy_args(self.binaries.scrcpy_exe, opts)
        self._save_config()

        enc_display = opts.video_encoder or "auto"
        self.pipeline_status_var.set(
            f"{opts.render_driver} | dec:{opts.hwdec} | enc:{enc_display}"
        )
        self.fps_status_var.set("--")
        self.skipped_status_var.set("0")
        self.status_led.itemconfigure(self._led_id, fill=ACCENT_GREEN)
        self._append_log(f"Launching: {format_command_line(args)}")

        try:
            self.runner.start(
                args,
                env=build_clean_env(self.binaries.adb_exe),
                cwd=str(DATA_DIR),
                window_icon_path=APP_DIR / "assets" / "smoothmirror.ico",
            )
            self.start_btn.configure(state=tk.DISABLED)
            self.stop_btn.configure(state=tk.NORMAL)
        except (OSError, RuntimeError) as exc:
            self.status_led.itemconfigure(self._led_id, fill=ACCENT_RED)
            self._append_log(f"Launch failed: {exc}")
            messagebox.showerror("Launch Failed", str(exc))

    def _stop_mirroring(self) -> None:
        self._append_log("Stopping scrcpy...")
        self.runner.stop()

    def _copy_command(self) -> None:
        scrcpy_path = self.binaries.scrcpy_exe or Path("scrcpy.exe")
        args = build_scrcpy_args(scrcpy_path, self._current_options())
        cmd = format_command_line(args)
        self.root.clipboard_clear()
        self.root.clipboard_append(cmd)
        self._append_log("Copied exact scrcpy command to clipboard.")

    def _export_presets(self) -> None:
        opts = self._current_options()
        hint = str(self.binaries.scrcpy_exe) if self.binaries.scrcpy_exe else None
        written = export_all_presets(PRESETS_DIR, base_options=opts, scrcpy_exe_hint=hint)
        self._save_config()
        names = ", ".join(p.name for p in written)
        self._append_log(f"Exported .BAT presets to {PRESETS_DIR}: {names}")
        messagebox.showinfo("Presets Exported", f"Generated:\n{names}\n\nin {PRESETS_DIR}")

    def _handle_fps_sample(self, sample: FpsSample) -> None:
        self.fps_status_var.set(f"{sample.fps:.0f} FPS")
        self.skipped_status_var.set(str(sample.skipped_frames))

    def _handle_process_exit(self, return_code: int, hint: Optional[str]) -> None:
        self.start_btn.configure(state=tk.NORMAL)
        self.stop_btn.configure(state=tk.DISABLED)
        self.pipeline_status_var.set("IDLE")
        self.status_led.itemconfigure(
            self._led_id, fill=ACCENT_CYAN if return_code == 0 else ACCENT_RED
        )
        self._append_log(f"scrcpy exited (code {return_code}).")
        if hint:
            self._append_log(f"DIAGNOSTIC HINT: {hint}")

    def _append_log(self, message: str) -> None:
        self.log_text.configure(state=tk.NORMAL)
        self.log_text.insert(tk.END, f"{message}\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state=tk.DISABLED)

    def _on_close(self) -> None:
        self._save_config()
        self.runner.stop()
        self.root.destroy()


def main() -> None:
    """Entry point for SmoothMirror GUI."""
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "Ezdeath26.SmoothMirror.Launcher"
            )
        except Exception:
            pass
    root = tk.Tk()
    SmoothMirrorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
