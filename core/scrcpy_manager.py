"""Locate and validate scrcpy.exe and adb.exe binaries, and detect scrcpy version."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

OFFICIAL_SCRCPY_RELEASES_URL = "https://github.com/Genymobile/scrcpy/releases"
MIN_RECOMMENDED_MAJOR = 5


@dataclass(frozen=True)
class ScrcpyVersion:
    """Parsed semantic version of scrcpy."""

    major: int
    minor: int
    patch: int
    raw: str

    @property
    def supports_hwdec(self) -> bool:
        """Return True if scrcpy is v5.0+ and supports --hwdec."""
        return self.major >= MIN_RECOMMENDED_MAJOR

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"


@dataclass(frozen=True)
class BinaryPaths:
    """Resolved paths to scrcpy.exe and adb.exe."""

    scrcpy_exe: Optional[Path]
    adb_exe: Optional[Path]
    version: Optional[ScrcpyVersion] = None

    @property
    def is_ready(self) -> bool:
        """Return True when both scrcpy.exe and adb.exe exist."""
        return (
            self.scrcpy_exe is not None
            and self.scrcpy_exe.is_file()
            and self.adb_exe is not None
            and self.adb_exe.is_file()
        )


def parse_scrcpy_version(output: str) -> Optional[ScrcpyVersion]:
    """Parse `scrcpy --version` output into a ScrcpyVersion object."""
    match = re.search(r"scrcpy\s+v?(\d+)\.(\d+)(?:\.(\d+))?", output, re.IGNORECASE)
    if not match:
        return None
    major = int(match.group(1))
    minor = int(match.group(2))
    patch = int(match.group(3) or 0)
    return ScrcpyVersion(major=major, minor=minor, patch=patch, raw=match.group(0))


def detect_scrcpy_version(scrcpy_exe: Path) -> Optional[ScrcpyVersion]:
    """Run `scrcpy --version` without a console window and parse its version."""
    if not scrcpy_exe.is_file():
        return None
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            [str(scrcpy_exe), "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=creationflags,
        )
        combined = f"{proc.stdout}\n{proc.stderr}"
        return parse_scrcpy_version(combined)
    except (OSError, subprocess.SubprocessError):
        return None


def _candidate_dirs(custom_dir: Optional[str], project_root: Path) -> list[Path]:
    """Return ordered directories to search for scrcpy.exe and adb.exe."""
    candidates: list[Path] = []
    if custom_dir:
        candidates.append(Path(custom_dir))

    candidates.extend(
        [
            project_root / "vendor" / "scrcpy",
            project_root / "scrcpy",
            project_root,
            project_root / "bin",
            Path(os.environ.get("LOCALAPPDATA", "")) / "scrcpy",
        ]
    )

    scrcpy_in_path = shutil.which("scrcpy.exe") or shutil.which("scrcpy")
    if scrcpy_in_path:
        candidates.append(Path(scrcpy_in_path).parent)

    return candidates


def locate_binaries(
    custom_scrcpy_dir: Optional[str] = None,
    project_root: Optional[Path] = None,
) -> BinaryPaths:
    """Locate scrcpy.exe and its bundled adb.exe (single-ADB-binary rule).

    Prioritizes the adb.exe located next to scrcpy.exe to avoid ADB server
    version conflicts that cause USB disconnects and frame drops.
    """
    root = project_root or Path(__file__).resolve().parent.parent
    scrcpy_exe: Optional[Path] = None
    adb_exe: Optional[Path] = None

    for directory in _candidate_dirs(custom_scrcpy_dir, root):
        if not directory or not directory.is_dir():
            continue
        candidate_scrcpy = directory / "scrcpy.exe"
        if candidate_scrcpy.is_file():
            scrcpy_exe = candidate_scrcpy.resolve()
            bundled_adb = directory / "adb.exe"
            if bundled_adb.is_file():
                adb_exe = bundled_adb.resolve()
            break

    if adb_exe is None:
        adb_in_path = shutil.which("adb.exe") or shutil.which("adb")
        if adb_in_path:
            adb_exe = Path(adb_in_path).resolve()

    version = detect_scrcpy_version(scrcpy_exe) if scrcpy_exe else None
    return BinaryPaths(scrcpy_exe=scrcpy_exe, adb_exe=adb_exe, version=version)


def build_clean_env(adb_exe: Optional[Path]) -> dict[str, str]:
    """Return a subprocess environment with ADB pinned to the bundled adb.exe."""
    env = os.environ.copy()
    if adb_exe and adb_exe.is_file():
        env["ADB"] = str(adb_exe)
    return env
