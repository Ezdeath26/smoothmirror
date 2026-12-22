"""Win32 helper to brand the launched scrcpy window & taskbar entry as SmoothMirror."""

from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Optional

_WM_SETICON = 0x0080
_ICON_SMALL = 0
_ICON_BIG = 1
_IMAGE_ICON = 1
_LR_LOADFROMFILE = 0x0010
_LR_DEFAULTSIZE = 0x0040


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _PROPERTYKEY(ctypes.Structure):
    _fields_ = [
        ("fmtid", _GUID),
        ("pid", wintypes.DWORD),
    ]


class _PROPVARIANT(ctypes.Structure):
    _fields_ = [
        ("vt", wintypes.WORD),
        ("wReserved1", wintypes.WORD),
        ("wReserved2", wintypes.WORD),
        ("wReserved3", wintypes.WORD),
        ("pwszVal", ctypes.c_wchar_p),
        ("extra", ctypes.c_void_p),
    ]


_VT_LPWSTR = 31

# {9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}
_FMTID_APPUSERMODEL = _GUID(
    0x9F4C2855,
    0x9F79,
    0x4B39,
    (ctypes.c_ubyte * 8)(0xA8, 0xD0, 0xE1, 0xD4, 0x2D, 0xE1, 0xD5, 0xF3),
)
_PKEY_APPUSERMODEL_ID = _PROPERTYKEY(_FMTID_APPUSERMODEL, 5)
_PKEY_APPUSERMODEL_RELAUNCH_ICON = _PROPERTYKEY(_FMTID_APPUSERMODEL, 3)
_PKEY_APPUSERMODEL_RELAUNCH_DISPLAY = _PROPERTYKEY(_FMTID_APPUSERMODEL, 4)

# IID_IPropertyStore: {886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}
_IID_IPROPERTYSTORE = _GUID(
    0x886D8EEB,
    0x8CF2,
    0x4446,
    (ctypes.c_ubyte * 8)(0x8D, 0x02, 0xCD, 0xBA, 0x1D, 0xBD, 0xCF, 0x99),
)


def _find_window_for_pid(pid: int) -> Optional[int]:
    """Return the first visible top-level HWND belonging to `pid`."""
    user32 = ctypes.windll.user32
    found_hwnd: Optional[int] = None

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def enum_cb(hwnd: int, _lparam: int) -> bool:
        nonlocal found_hwnd
        if not user32.IsWindowVisible(hwnd):
            return True
        win_pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(win_pid))
        if win_pid.value == pid:
            found_hwnd = hwnd
            return False
        return True

    user32.EnumWindows(enum_cb, 0)
    return found_hwnd


def _set_window_taskbar_properties(hwnd: int, ico_path: Path) -> None:
    """Set AppUserModel properties via SHGetPropertyStoreForWindow so taskbar shows SmoothMirror."""
    try:
        shell32 = ctypes.windll.shell32
        ole32 = ctypes.windll.ole32
        ole32.CoInitialize(None)
        store_ptr = ctypes.c_void_p()
        hr = shell32.SHGetPropertyStoreForWindow(
            wintypes.HWND(hwnd),
            ctypes.byref(_IID_IPROPERTYSTORE),
            ctypes.byref(store_ptr),
        )
        if hr != 0 or not store_ptr.value:
            return

        vtable = ctypes.cast(
            ctypes.cast(store_ptr, ctypes.POINTER(ctypes.c_void_p)).contents,
            ctypes.POINTER(ctypes.c_void_p),
        )
        # IPropertyStore::SetValue is at vtable index 6, Commit at 7, Release at 2
        set_value_fn = ctypes.WINFUNCTYPE(
            ctypes.HRESULT,
            ctypes.c_void_p,
            ctypes.POINTER(_PROPERTYKEY),
            ctypes.POINTER(_PROPVARIANT),
        )(vtable[6])
        commit_fn = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p)(vtable[7])
        release_fn = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtable[2])

        for pkey, val in (
            (_PKEY_APPUSERMODEL_ID, "Ezdeath26.SmoothMirror.MirrorWindow"),
            (_PKEY_APPUSERMODEL_RELAUNCH_DISPLAY, "SmoothMirror"),
            (_PKEY_APPUSERMODEL_RELAUNCH_ICON, f"{ico_path},0"),
        ):
            pv = _PROPVARIANT()
            pv.vt = _VT_LPWSTR
            pv.pwszVal = val
            set_value_fn(store_ptr, ctypes.byref(pkey), ctypes.byref(pv))

        commit_fn(store_ptr)
        release_fn(store_ptr)
    except Exception:
        pass


def brand_mirror_window_async(pid: int, ico_path: Path, timeout_sec: float = 10.0) -> None:
    """Wait briefly for scrcpy's window and apply SmoothMirror icon + taskbar identity."""
    if sys.platform != "win32" or not ico_path.is_file():
        return

    def worker() -> None:
        user32 = ctypes.windll.user32
        deadline = time.monotonic() + timeout_sec
        hwnd: Optional[int] = None
        while time.monotonic() < deadline:
            hwnd = _find_window_for_pid(pid)
            if hwnd:
                break
            time.sleep(0.15)
        if not hwnd:
            return

        hicon_small = user32.LoadImageW(
            None, str(ico_path), _IMAGE_ICON, 16, 16, _LR_LOADFROMFILE
        )
        hicon_big = user32.LoadImageW(
            None, str(ico_path), _IMAGE_ICON, 48, 48, _LR_LOADFROMFILE | _LR_DEFAULTSIZE
        )
        if hicon_small:
            user32.SendMessageW(hwnd, _WM_SETICON, _ICON_SMALL, hicon_small)
        if hicon_big:
            user32.SendMessageW(hwnd, _WM_SETICON, _ICON_BIG, hicon_big)

        _set_window_taskbar_properties(hwnd, ico_path)

    threading.Thread(target=worker, name="SmoothMirrorWin32Brand", daemon=True).start()
