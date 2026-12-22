"""First-run dependency check and official scrcpy v5.1+ verification for SmoothMirror."""

from __future__ import annotations

import sys
from pathlib import Path

from core.adb_helper import list_usb_devices
from core.scrcpy_manager import OFFICIAL_SCRCPY_RELEASES_URL, locate_binaries

PROJECT_ROOT = Path(__file__).resolve().parent


def main() -> int:
    """Verify Python version, Tkinter, scrcpy.exe v5.1+, adb.exe, and USB devices."""
    print("=== SmoothMirror Setup & Environment Check ===")
    print(f"Python: {sys.version.split()[0]}")

    if sys.version_info < (3, 10):
        print("[FAIL] Python 3.10+ is required.")
        return 1

    try:
        import tkinter  # noqa: F401
        print("[OK]   Tkinter GUI toolkit available.")
    except ImportError:
        print("[FAIL] Tkinter is not available in this Python installation.")
        return 1

    bins = locate_binaries(project_root=PROJECT_ROOT)
    if not bins.is_ready:
        print("[WARN] scrcpy.exe and/or adb.exe not found.")
        print(f"       Download official scrcpy v5.1+ from: {OFFICIAL_SCRCPY_RELEASES_URL}")
        print(f"       Extract into: {PROJECT_ROOT / 'vendor' / 'scrcpy'} (or add to PATH).")
        return 1

    print(f"[OK]   scrcpy.exe: {bins.scrcpy_exe}")
    print(f"[OK]   adb.exe:    {bins.adb_exe}")

    if bins.version:
        print(f"[OK]   Detected scrcpy version: {bins.version}")
        if not bins.version.supports_hwdec:
            print("[WARN] scrcpy < v5.0 detected. --hwdec will be omitted; v5.1+ is recommended.")
    else:
        print("[WARN] Could not parse scrcpy --version output.")

    devices, err = list_usb_devices(bins.adb_exe)
    if err:
        print(f"[WARN] ADB check: {err}")
    elif not devices:
        print("[INFO] No USB Android devices currently attached.")
    else:
        for dev in devices:
            print(f"[OK]   USB Device: {dev.display_label}")

    print("\nReady! Run: python smoothmirror_gui.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
