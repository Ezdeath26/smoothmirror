"""Build validated scrcpy v5.x CLI argument lists and export standalone .bat presets."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

PRESETS: dict[str, dict[str, str | int]] = {
    "360p60": {
        "label": "360p @ 60 FPS (Ultra-Light)",
        "max_size": 640,
        "max_fps": 60,
        "bitrate": "3M",
    },
    "720p60": {
        "label": "720p @ 60 FPS (Balanced Default)",
        "max_size": 1280,
        "max_fps": 60,
        "bitrate": "8M",
    },
    "1080p60": {
        "label": "1080p @ 60 FPS (Full HD)",
        "max_size": 1920,
        "max_fps": 60,
        "bitrate": "14M",
    },
}

VALID_CODECS = ("h264", "h265")
VALID_HWDEC = ("auto", "disabled")
VALID_BUFFERS_MS = (0, 33, 50)
VALID_RENDER_DRIVERS = ("default", "direct3d", "opengl", "vulkan")


@dataclass(frozen=True)
class MirrorOptions:
    """Configuration options for a SmoothMirror scrcpy session."""

    preset_key: str = "720p60"
    serial: str = ""
    device_model: str = "Android"
    bitrate_mbps: Optional[int] = None  # 2..24, overrides preset bitrate when set
    codec: str = "h264"
    video_encoder: str = ""  # Empty means scrcpy auto-selects
    hwdec: str = "auto"
    video_buffer_ms: int = 33
    render_driver: str = "default"
    keyframe_recovery: bool = False
    no_audio: bool = False
    turn_screen_off: bool = False
    stay_awake: bool = True
    power_off_on_close: bool = False
    always_on_top: bool = False
    record_mkv: bool = False
    recordings_dir: str = "recordings"
    supports_hwdec: bool = True


def _effective_bitrate(options: MirrorOptions) -> str:
    """Return validated bitrate string like '8M'."""
    if options.bitrate_mbps is not None:
        clamped = max(2, min(24, int(options.bitrate_mbps)))
        return f"{clamped}M"
    preset = PRESETS.get(options.preset_key, PRESETS["720p60"])
    return str(preset["bitrate"])


def build_scrcpy_args(
    scrcpy_exe: Path | str,
    options: MirrorOptions,
    *,
    use_usb_flag_when_no_serial: bool = True,
    timestamp: Optional[str] = None,
) -> list[str]:
    """Build an exact, validated scrcpy CLI argument list (no shell=True)."""
    preset = PRESETS.get(options.preset_key, PRESETS["720p60"])
    bitrate = _effective_bitrate(options)

    args: list[str] = [str(scrcpy_exe)]

    if options.serial:
        args.extend(["-s", options.serial])
    elif use_usb_flag_when_no_serial:
        args.append("-d")

    args.extend(
        [
            f"--max-size={preset['max_size']}",
            f"--max-fps={preset['max_fps']}",
            f"--video-bit-rate={bitrate}",
            f"--video-codec={options.codec if options.codec in VALID_CODECS else 'h264'}",
        ]
    )

    if options.video_encoder:
        args.append(f"--video-encoder={options.video_encoder}")

    if options.supports_hwdec and options.hwdec in VALID_HWDEC:
        args.append(f"--hwdec={options.hwdec}")

    if options.video_buffer_ms in VALID_BUFFERS_MS:
        args.append(f"--video-buffer={options.video_buffer_ms}")

    if options.render_driver in VALID_RENDER_DRIVERS and options.render_driver != "default":
        args.append(f"--render-driver={options.render_driver}")

    if options.keyframe_recovery:
        args.append("--video-codec-options=i-frame-interval=1")

    if options.no_audio:
        args.append("--no-audio")

    if options.turn_screen_off:
        args.append("--turn-screen-off")

    if options.stay_awake:
        args.append("--stay-awake")

    if options.power_off_on_close:
        args.append("--power-off-on-close")

    if options.always_on_top:
        args.append("--always-on-top")

    if options.record_mkv:
        ts = timestamp or datetime.now().strftime("%Y%m%d_%H%M%S")
        rec_dir = Path(options.recordings_dir or "recordings")
        rec_path = rec_dir / f"capture_{ts}.mkv"
        args.append(f"--record={rec_path.as_posix()}")

    args.append("--print-fps")

    model_clean = (options.device_model or "Android").replace('"', "").strip()
    args.append(f"--window-title=SmoothMirror - {model_clean} ({options.preset_key})")

    return args


def format_command_line(args: list[str]) -> str:
    """Format an argument list into a Windows CMD-safe display string."""
    return subprocess.list2cmdline(args)


def _quote_bat_arg(arg: str) -> str:
    """Quote a single CLI argument safely for Windows .bat files."""
    if any(ch in arg for ch in (' ', '\t', '"', '&', '|', '<', '>', '^')):
        escaped = arg.replace('"', '\\"')
        return f'"{escaped}"'
    return arg


def generate_bat_content(
    preset_key: str,
    options: Optional[MirrorOptions] = None,
    scrcpy_exe_hint: Optional[str] = None,
) -> str:
    """Generate standalone zero-overhead Windows CMD .bat script for a preset."""
    preset = PRESETS.get(preset_key, PRESETS["720p60"])
    opts = options or MirrorOptions(preset_key=preset_key, serial="", device_model="USB")
    if opts.preset_key != preset_key:
        opts = MirrorOptions(
            preset_key=preset_key,
            serial="",
            device_model="USB",
            bitrate_mbps=None,
            codec=opts.codec,
            video_encoder=opts.video_encoder,
            hwdec=opts.hwdec,
            video_buffer_ms=opts.video_buffer_ms,
            render_driver=opts.render_driver,
            keyframe_recovery=opts.keyframe_recovery,
            no_audio=opts.no_audio,
            turn_screen_off=opts.turn_screen_off,
            stay_awake=opts.stay_awake,
            power_off_on_close=opts.power_off_on_close,
            always_on_top=opts.always_on_top,
            record_mkv=opts.record_mkv,
            recordings_dir=opts.recordings_dir,
            supports_hwdec=opts.supports_hwdec,
        )

    # For standalone .bat presets, always target USB (-d) rather than a hardcoded serial
    # unless the caller explicitly kept a serial.
    args = build_scrcpy_args("%SCRCPY_EXE%", opts, use_usb_flag_when_no_serial=True)
    # Replace the first element with "%SCRCPY_EXE%" and format flags
    flag_str = " ".join(_quote_bat_arg(a) for a in args[1:])

    fallback_hint = scrcpy_exe_hint or r"%~dp0..\vendor\scrcpy\scrcpy.exe"

    lines = [
        "@echo off",
        "setlocal enabledelayedexpansion",
        f"title SmoothMirror - {preset['label']}",
        "",
        ":: Zero-overhead pure-CMD USB launcher for scrcpy v5.1+",
        ":: Resolve scrcpy.exe dynamically relative to this script (%~dp0)",
        'set "SCRCPY_EXE="',
        'if exist "%~dp0..\\vendor\\scrcpy\\scrcpy.exe" set "SCRCPY_EXE=%~dp0..\\vendor\\scrcpy\\scrcpy.exe"',
        'if not defined SCRCPY_EXE if exist "%~dp0..\\scrcpy\\scrcpy.exe" set "SCRCPY_EXE=%~dp0..\\scrcpy\\scrcpy.exe"',
        'if not defined SCRCPY_EXE if exist "%~dp0..\\scrcpy.exe" set "SCRCPY_EXE=%~dp0..\\scrcpy.exe"',
        f'if not defined SCRCPY_EXE if exist "{fallback_hint}" set "SCRCPY_EXE={fallback_hint}"',
        "if not defined SCRCPY_EXE (",
        "    for %%I in (scrcpy.exe) do set \"SCRCPY_EXE=%%~$PATH:I\"",
        ")",
        "",
        "if not defined SCRCPY_EXE (",
        "    echo [ERROR] scrcpy.exe not found.",
        "    echo Download official scrcpy v5.1+ from: https://github.com/Genymobile/scrcpy/releases",
        "    pause",
        "    exit /b 1",
        ")",
        "",
        ":: Enforce single ADB binary rule (use scrcpy's bundled adb.exe)",
        'for %%D in ("%SCRCPY_EXE%") do set "SCRCPY_DIR=%%~dpD"',
        'if exist "%SCRCPY_DIR%adb.exe" set "ADB=%SCRCPY_DIR%adb.exe"',
        "",
        'pushd "%~dp0.." >nul',
        f'"%SCRCPY_EXE%" {flag_str}',
        "set \"EXIT_CODE=%ERRORLEVEL%\"",
        "popd >nul",
        "",
        "if not \"%EXIT_CODE%\"==\"0\" (",
        "    echo.",
        "    echo [SmoothMirror] scrcpy exited with code %EXIT_CODE%.",
        "    echo Check USB debugging / RSA prompt / Xiaomi Security settings.",
        "    pause",
        ")",
        "exit /b %EXIT_CODE%",
        "",
    ]
    return "\r\n".join(lines)


def export_all_presets(
    presets_dir: Path,
    base_options: Optional[MirrorOptions] = None,
    scrcpy_exe_hint: Optional[str] = None,
) -> list[Path]:
    """Write start_360p60.bat, start_720p60.bat, and start_1080p60.bat."""
    presets_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for key in ("360p60", "720p60", "1080p60"):
        out_path = presets_dir / f"start_{key}.bat"
        content = generate_bat_content(
            preset_key=key,
            options=base_options,
            scrcpy_exe_hint=scrcpy_exe_hint,
        )
        out_path.write_text(content, encoding="utf-8")
        written.append(out_path)
    return written
