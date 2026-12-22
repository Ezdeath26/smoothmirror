"""cx_Freeze 64-bit MSI installer configuration for SmoothMirror + bundled scrcpy."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from cx_Freeze import Executable, setup
from cx_Freeze.winversioninfo import VersionInfo

ROOT = Path(__file__).resolve().parent

include_files: list[tuple[str, str]] = [
    (str(ROOT / "presets"), "presets"),
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "config.json"), "config.json"),
    (str(ROOT / "README.md"), "README.md"),
    (str(ROOT / "LICENSE"), "LICENSE"),
]

scrcpy_dir = ROOT / "scrcpy"
if scrcpy_dir.is_dir():
    staged_scrcpy = ROOT / "build" / "staged_scrcpy"
    if staged_scrcpy.exists():
        shutil.rmtree(staged_scrcpy)
    shutil.copytree(scrcpy_dir, staged_scrcpy)
    staged_exe = staged_scrcpy / "scrcpy.exe"
    if staged_exe.is_file():
        VersionInfo(
            "5.1.0",
            internal_name="scrcpy",
            original_filename="scrcpy.exe",
            comments="Powered by scrcpy (Romain Vimont & Genymobile)",
            company="Ezdeath26",
            description="Smooth Copy (Mirror)",
            copyright="Romain Vimont, Genymobile (scrcpy)",
            product="Smooth Copy (Mirror)",
        ).stamp(str(staged_exe))
    include_files.append((str(staged_scrcpy), "vendor/scrcpy"))

build_exe_options = {
    "packages": ["core", "tkinter"],
    "includes": [
        "tkinter.ttk",
        "tkinter.scrolledtext",
        "tkinter.filedialog",
        "tkinter.messagebox",
    ],
    "include_files": include_files,
    "excludes": ["unittest", "test"],
    "optimize": 1,
}

# Start Menu folder + Uninstall shortcut + Add/Remove Programs metadata
msi_data = {
    "Directory": [
        ("ProgramMenuFolder", "TARGETDIR", "."),
        ("SmoothMirrorMenu", "ProgramMenuFolder", "SmoothMirror"),
    ],
    "Shortcut": [
        (
            "StartMenuLaunch",
            "SmoothMirrorMenu",
            "SmoothMirror",
            "TARGETDIR",
            "[TARGETDIR]SmoothMirror.exe",
            None,
            "Universal USB Android 60 FPS Screen Mirroring Launcher",
            None,
            None,
            None,
            None,
            "TARGETDIR",
        ),
        (
            "StartMenuUninstall",
            "SmoothMirrorMenu",
            "Uninstall SmoothMirror",
            "TARGETDIR",
            "[System64Folder]msiexec.exe",
            "/x [ProductCode]",
            "Uninstall SmoothMirror from this PC",
            None,
            None,
            None,
            None,
            "TARGETDIR",
        ),
    ],
    "Property": [
        ("ARPURLINFOABOUT", "https://github.com/Ezdeath26/smoothmirror"),
        ("ARPHELPLINK", "https://github.com/Ezdeath26/smoothmirror/issues"),
        ("ARPCOMMENTS", "Powered by scrcpy (Romain Vimont & Genymobile)"),
    ],
}

bdist_msi_options = {
    "upgrade_code": "{8F4A2E71-9D3C-4B8E-A12F-6C7E8B9D0A42}",
    "add_to_path": False,
    "all_users": True,
    "initial_target_dir": r"[WindowsVolume]SmoothMirror",
    "install_icon": str(ROOT / "assets" / "smoothmirror.ico"),
    "license_file": str(ROOT / "installer" / "LicenseCredits.rtf"),
    "launch_on_finish": True,
    "output_name": "SmoothMirror-Setup-x64.msi",
    "summary_data": {
        "author": "Ezdeath26",
        "comments": "SmoothMirror — Universal USB Android 60 FPS Screen Mirroring Launcher",
        "keywords": "SmoothMirror, scrcpy, Android, USB, 60FPS, OBS, TikTok",
    },
    "data": msi_data,
}

base = "gui" if sys.platform == "win32" else None

executables = [
    Executable(
        script=str(ROOT / "smoothmirror_gui.py"),
        base=base,
        target_name="SmoothMirror.exe",
        icon=str(ROOT / "assets" / "smoothmirror.ico"),
        shortcut_name="SmoothMirror",
        shortcut_dir="DesktopFolder",
    )
]

setup(
    name="SmoothMirror",
    version="1.0.0",
    description="SmoothMirror — Universal USB Android Screen Mirroring Launcher (64-bit)",
    author="Ezdeath26",
    options={
        "build_exe": build_exe_options,
        "bdist_msi": bdist_msi_options,
    },
    executables=executables,
)
