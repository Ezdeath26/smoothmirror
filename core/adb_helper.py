"""ADB USB device polling, status detection, and dynamic scrcpy encoder discovery."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from core.scrcpy_manager import build_clean_env


@dataclass(frozen=True)
class AdbDevice:
    """Represents a USB-connected Android device from `adb devices -l`."""

    serial: str
    status: str  # e.g. 'device', 'unauthorized', 'offline'
    model: str
    product: str = ""
    transport_id: str = ""

    @property
    def is_authorized(self) -> bool:
        """Return True if device is authorized and ready for mirroring."""
        return self.status == "device"

    @property
    def display_label(self) -> str:
        """Human-readable label for dropdowns."""
        model_name = self.model or "Android Device"
        return f"{model_name} [{self.serial}] ({self.status})"


@dataclass(frozen=True)
class VideoEncoder:
    """Represents a parsed video encoder from `scrcpy --list-encoders`."""

    codec: str  # e.g. 'h264', 'h265', 'av1'
    name: str   # e.g. 'c2.mtk.avc.encoder'
    is_hardware: bool

    @property
    def kind_label(self) -> str:
        """Return 'HW' for hardware encoders or 'SW' for software encoders."""
        return "HW" if self.is_hardware else "SW"

    @property
    def display_label(self) -> str:
        """Human-readable label for encoder dropdown."""
        return f"[{self.kind_label}] {self.name} ({self.codec})"


def _is_network_serial(serial: str) -> bool:
    """Return True if serial looks like a TCP/IP or wireless ADB target."""
    return ":" in serial or "._tcp" in serial or serial.startswith("adb-")


def parse_adb_devices_output(output: str) -> list[AdbDevice]:
    """Parse `adb devices -l` stdout and return USB-only AdbDevice entries."""
    devices: list[AdbDevice] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or line.lower().startswith("list of devices"):
            continue
        if line.startswith("*"):
            # Skip daemon startup notices like "* daemon started successfully"
            continue

        parts = line.split()
        if len(parts) < 2:
            continue

        serial = parts[0]
        status = parts[1]

        if _is_network_serial(serial):
            continue

        attrs: dict[str, str] = {}
        for token in parts[2:]:
            if ":" in token:
                key, value = token.split(":", 1)
                attrs[key] = value

        model = attrs.get("model", "").replace("_", " ").strip()
        product = attrs.get("product", "").strip()
        transport_id = attrs.get("transport_id", "").strip()

        devices.append(
            AdbDevice(
                serial=serial,
                status=status,
                model=model or product or "Android Device",
                product=product,
                transport_id=transport_id,
            )
        )
    return devices


def list_usb_devices(adb_exe: Optional[Path]) -> tuple[list[AdbDevice], Optional[str]]:
    """Run `adb devices -l` and return (usb_devices, error_message)."""
    if adb_exe is None or not adb_exe.is_file():
        return [], "adb.exe not found. Please configure your scrcpy folder."

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            [str(adb_exe), "devices", "-l"],
            capture_output=True,
            text=True,
            timeout=6,
            env=build_clean_env(adb_exe),
            creationflags=creationflags,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "ADB command failed").strip()
            return [], err
        return parse_adb_devices_output(proc.stdout), None
    except subprocess.TimeoutExpired:
        return [], "ADB timed out while polling USB devices."
    except OSError as exc:
        return [], f"Failed to execute adb.exe: {exc}"


_ENCODER_LINE_RE = re.compile(
    r"--video-codec=(?P<codec>[a-zA-Z0-9_]+)\s+--video-encoder=(?P<quote>['\"]?)(?P<name>[^\s'\"]+)(?P=quote)\s*(?:\((?P<kind>hw|sw)\))?",
    re.IGNORECASE,
)


def parse_list_encoders_output(output: str) -> list[VideoEncoder]:
    """Parse `scrcpy --list-encoders` output, prioritizing (hw) over (sw)."""
    encoders: list[VideoEncoder] = []
    seen: set[tuple[str, str]] = set()

    for line in output.splitlines():
        match = _ENCODER_LINE_RE.search(line)
        if not match:
            continue
        codec = match.group("codec").lower()
        name = match.group("name").strip()
        kind = (match.group("kind") or "").lower()
        is_hw = kind == "hw"

        key = (codec, name)
        if key in seen:
            continue
        seen.add(key)
        encoders.append(VideoEncoder(codec=codec, name=name, is_hardware=is_hw))

    # Sort hardware encoders first, then alphabetically by codec and name
    encoders.sort(key=lambda enc: (not enc.is_hardware, enc.codec, enc.name.lower()))
    return encoders


def discover_video_encoders(
    scrcpy_exe: Optional[Path],
    adb_exe: Optional[Path],
    serial: str,
) -> tuple[list[VideoEncoder], Optional[str]]:
    """Run `scrcpy -s <serial> --list-encoders` and return sorted encoders."""
    if scrcpy_exe is None or not scrcpy_exe.is_file():
        return [], "scrcpy.exe not found."
    if not serial:
        return [], "No USB device serial selected."

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.run(
            [str(scrcpy_exe), "-s", serial, "--list-encoders"],
            capture_output=True,
            text=True,
            timeout=10,
            env=build_clean_env(adb_exe),
            creationflags=creationflags,
        )
        combined = f"{proc.stdout}\n{proc.stderr}"
        encoders = parse_list_encoders_output(combined)
        if not encoders and proc.returncode != 0:
            return [], (proc.stderr or proc.stdout or "Failed to list encoders").strip()
        return encoders, None
    except subprocess.TimeoutExpired:
        return [], "Timed out querying device encoders."
    except OSError as exc:
        return [], f"Failed to run scrcpy --list-encoders: {exc}"
