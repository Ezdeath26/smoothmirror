"""Unit tests for core.command_builder."""

from __future__ import annotations

import unittest
from pathlib import Path

from core.command_builder import MirrorOptions, build_scrcpy_args, generate_bat_content


class TestCommandBuilder(unittest.TestCase):
    def test_presets_and_exact_flags_v5(self) -> None:
        opts = MirrorOptions(
            preset_key="720p60",
            serial="ABC123456",
            device_model="POCO F5",
            codec="h264",
            hwdec="auto",
            video_buffer_ms=33,
            render_driver="opengl",
            keyframe_recovery=True,
            no_audio=True,
            turn_screen_off=True,
            stay_awake=True,
            power_off_on_close=True,
            always_on_top=True,
            record_mkv=True,
            recordings_dir="recordings",
            supports_hwdec=True,
        )
        args = build_scrcpy_args(
            Path("scrcpy/scrcpy.exe"),
            opts,
            timestamp="20261222_130000",
        )
        self.assertEqual(args[0], str(Path("scrcpy/scrcpy.exe")))
        self.assertIn("-s", args)
        self.assertIn("ABC123456", args)
        self.assertIn("--max-size=1280", args)
        self.assertIn("--max-fps=60", args)
        self.assertIn("--video-bit-rate=8M", args)
        self.assertIn("--video-codec=h264", args)
        self.assertIn("--hwdec=auto", args)
        self.assertIn("--video-buffer=33", args)
        self.assertIn("--render-driver=opengl", args)
        self.assertIn("--video-codec-options=i-frame-interval=1", args)
        self.assertIn("--no-audio", args)
        self.assertIn("--turn-screen-off", args)
        self.assertIn("--stay-awake", args)
        self.assertIn("--power-off-on-close", args)
        self.assertIn("--always-on-top", args)
        self.assertIn("--record=recordings/capture_20261222_130000.mkv", args)
        self.assertIn("--print-fps", args)
        self.assertIn("--window-title=SmoothMirror - POCO F5 (720p60)", args)

    def test_omits_hwdec_on_v4_and_default_render_driver(self) -> None:
        opts = MirrorOptions(
            preset_key="1080p60",
            serial="",
            bitrate_mbps=20,
            render_driver="default",
            supports_hwdec=False,
        )
        args = build_scrcpy_args("scrcpy.exe", opts)
        self.assertIn("-d", args)
        self.assertIn("--max-size=1920", args)
        self.assertIn("--video-bit-rate=20M", args)
        self.assertFalse(any(a.startswith("--hwdec") for a in args))
        self.assertFalse(any(a.startswith("--render-driver") for a in args))

    def test_bat_generation_contains_usb_flag_and_adb_pinning(self) -> None:
        bat = generate_bat_content("360p60")
        self.assertIn("-d", bat)
        self.assertIn("--max-size=640", bat)
        self.assertIn("--max-fps=60", bat)
        self.assertIn("--video-bit-rate=3M", bat)
        self.assertIn(r"%~dp0..\vendor\scrcpy\scrcpy.exe", bat)
        self.assertIn('set "ADB=%SCRCPY_DIR%adb.exe"', bat)
        self.assertIn("https://github.com/Genymobile/scrcpy/releases", bat)


if __name__ == "__main__":
    unittest.main()
