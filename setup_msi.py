"""cx_Freeze MSI installer configuration for SmoothMirror + bundled scrcpy."""

from __future__ import annotations

import sys
from pathlib import Path

from cx_Freeze import Executable, setup

ROOT = Path(__file__).resolve().parent

include_files: list[tuple[str, str]] = [
    (str(ROOT / "presets"), "presets"),
    (str(ROOT / "config.json"), "config.json"),
    (str(ROOT / "README.md"), "README.md"),
]

scrcpy_dir = ROOT / "scrcpy"
if scrcpy_dir.is_dir():
    include_files.append((str(scrcpy_dir), "scrcpy"))

build_exe_options = {
    "packages": ["core", "tkinter"],
    "includes": ["tkinter.ttk", "tkinter.scrolledtext", "tkinter.filedialog", "tkinter.messagebox"],
    "include_files": include_files,
    "excludes": ["unittest", "test"],
    "optimize": 1,
}

bdist_msi_options = {
    "upgrade_code": "{8F4A2E71-9D3C-4B8E-A12F-6C7E8B9D0A42}",
    "add_to_path": False,
    "initial_target_dir": r"[ProgramFiles64Folder]\SmoothMirror",
    "install_icon": None,
}

base = "gui" if sys.platform == "win32" else None

executables = [
    Executable(
        script=str(ROOT / "smoothmirror_gui.py"),
        base=base,
        target_name="SmoothMirror.exe",
        shortcut_name="SmoothMirror",
        shortcut_dir="DesktopFolder",
    )
]

setup(
    name="SmoothMirror",
    version="1.0.0",
    description="SmoothMirror — Ultra-Stable USB Android Screen Mirroring Launcher",
    author="SmoothMirror",
    options={
        "build_exe": build_exe_options,
        "bdist_msi": bdist_msi_options,
    },
    executables=executables,
)
