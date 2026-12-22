"""Non-blocking stdout telemetry reader for scrcpy --print-fps and error diagnosis."""

from __future__ import annotations

import re
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from core.win32_window import brand_mirror_window_async

_FPS_RE = re.compile(
    r"INFO:\s*(\d+(?:\.\d+)?)\s*fps(?:\s*\(\+(\d+)\s*frames?\s*skipped\))?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class FpsSample:
    """Parsed FPS and skipped-frame sample from scrcpy stdout."""

    fps: float
    skipped_frames: int = 0


def parse_fps_line(line: str) -> Optional[FpsSample]:
    """Parse a single scrcpy stdout line for `--print-fps` telemetry."""
    match = _FPS_RE.search(line)
    if not match:
        return None
    fps = float(match.group(1))
    skipped = int(match.group(2) or 0)
    return FpsSample(fps=fps, skipped_frames=skipped)


def diagnose_scrcpy_output(output: str, return_code: int) -> Optional[str]:
    """Return a human-readable troubleshooting hint for common scrcpy errors."""
    lower = output.lower()
    if "inject_events" in lower or "securityexception" in lower:
        return (
            "Input injection blocked (INJECT_EVENTS). Some Android skins require an extra toggle "
            "in Developer Options (such as 'Disable permission monitoring' or 'USB debugging "
            "(Security settings)'), followed by a one-time reboot."
        )
    if "unauthorized" in lower:
        return (
            "Device is unauthorized. Unlock your phone and accept the 'Allow USB debugging' "
            "RSA fingerprint prompt."
        )
    if "could not find any adb device" in lower or "no adb devices" in lower:
        return (
            "No USB device found. Use a data-capable USB cable plugged directly into a "
            "motherboard/laptop USB port (avoid unpowered hubs)."
        )
    if "hwdec" in lower or "decoder" in lower and "error" in lower:
        return (
            "Hardware decoder error detected. Try switching Host Decoding (--hwdec) to "
            "'disabled' or changing Render Driver to 'opengl' or 'direct3d'."
        )
    if return_code != 0:
        return (
            f"scrcpy exited with code {return_code}. Try switching --video-buffer to 33 ms, "
            "unlocking the phone screen before starting, or checking the USB Troubleshooting tab."
        )
    return None


class ScrcpyProcessRunner:
    """Manages a scrcpy subprocess and a tiny daemon thread reading stdout."""

    def __init__(
        self,
        on_fps: Callable[[FpsSample], None],
        on_log: Callable[[str], None],
        on_exit: Callable[[int, Optional[str]], None],
    ) -> None:
        self._on_fps = on_fps
        self._on_log = on_log
        self._on_exit = on_exit
        self._proc: Optional[subprocess.Popen[str]] = None
        self._thread: Optional[threading.Thread] = None
        self._recent_lines: list[str] = []
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        """Return True if the scrcpy subprocess is currently alive."""
        return self._proc is not None and self._proc.poll() is None

    def start(
        self,
        args: list[str],
        env: dict[str, str],
        cwd: Optional[str] = None,
        window_icon_path: Optional[Path] = None,
    ) -> None:
        """Launch scrcpy without shell=True and start the telemetry reader thread."""
        if self.is_running:
            raise RuntimeError("scrcpy is already running.")

        self._recent_lines.clear()
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self._proc = subprocess.Popen(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            env=env,
            cwd=cwd,
            creationflags=creationflags,
        )
        self._thread = threading.Thread(
            target=self._reader_loop,
            name="SmoothMirrorTelemetry",
            daemon=True,
        )
        self._thread.start()

        if window_icon_path is not None and self._proc.pid:
            brand_mirror_window_async(self._proc.pid, window_icon_path)

    def stop(self, timeout: float = 3.0) -> None:
        """Gracefully terminate the running scrcpy process."""
        proc = self._proc
        if proc is None or proc.poll() is not None:
            return
        try:
            proc.terminate()
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
        except OSError:
            pass

    def _reader_loop(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return

        try:
            for raw_line in proc.stdout:
                line = raw_line.rstrip("\r\n")
                if not line:
                    continue
                with self._lock:
                    self._recent_lines.append(line)
                    if len(self._recent_lines) > 50:
                        self._recent_lines.pop(0)

                sample = parse_fps_line(line)
                if sample is not None:
                    self._on_fps(sample)
                else:
                    self._on_log(line)
        finally:
            return_code = proc.wait()
            with self._lock:
                combined = "\n".join(self._recent_lines)
            hint = diagnose_scrcpy_output(combined, return_code)
            self._on_exit(return_code, hint)
