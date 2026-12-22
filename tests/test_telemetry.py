"""Unit tests for core.telemetry and core.adb_helper."""

from __future__ import annotations

import unittest

from core.adb_helper import parse_adb_devices_output, parse_list_encoders_output
from core.scrcpy_manager import parse_scrcpy_version
from core.telemetry import diagnose_scrcpy_output, parse_fps_line


class TestTelemetryAndAdb(unittest.TestCase):
    def test_parse_fps_lines(self) -> None:
        s1 = parse_fps_line("INFO: 60 fps")
        self.assertIsNotNone(s1)
        assert s1 is not None
        self.assertEqual(s1.fps, 60.0)
        self.assertEqual(s1.skipped_frames, 0)

        s2 = parse_fps_line("INFO: 57 fps (+3 frames skipped)")
        self.assertIsNotNone(s2)
        assert s2 is not None
        self.assertEqual(s2.fps, 57.0)
        self.assertEqual(s2.skipped_frames, 3)

        self.assertIsNone(parse_fps_line("INFO: Texture: 1280x720"))

    def test_diagnose_inject_events(self) -> None:
        hint = diagnose_scrcpy_output(
            "java.lang.SecurityException: Injecting input events requires INJECT_EVENTS permission",
            return_code=1,
        )
        self.assertIsNotNone(hint)
        assert hint is not None
        self.assertIn("INJECT_EVENTS", hint)
        self.assertIn("Developer Options", hint)

    def test_parse_adb_devices_filters_network_and_keeps_usb(self) -> None:
        mock_out = (
            "List of devices attached\n"
            "* daemon started successfully\n"
            "1234567890ABCDEF       device product:marble model:23049PCD8G device:marble transport_id:1\n"
            "192.168.1.50:5555      device product:marble model:23049PCD8G transport_id:2\n"
            "UNAUTH999              unauthorized usb:1-2 transport_id:3\n"
        )
        devices = parse_adb_devices_output(mock_out)
        self.assertEqual(len(devices), 2)
        self.assertEqual(devices[0].serial, "1234567890ABCDEF")
        self.assertTrue(devices[0].is_authorized)
        self.assertEqual(devices[0].model, "23049PCD8G")
        self.assertEqual(devices[1].serial, "UNAUTH999")
        self.assertFalse(devices[1].is_authorized)
        self.assertEqual(devices[1].status, "unauthorized")

    def test_parse_list_encoders_prioritizes_hw(self) -> None:
        mock_out = (
            "INFO: List of video encoders:\n"
            "    --video-codec=h264 --video-encoder='c2.android.avc.encoder' (sw)\n"
            "    --video-codec=h264 --video-encoder='c2.mtk.avc.encoder' (hw)\n"
            "    --video-codec=h265 --video-encoder='c2.mtk.hevc.encoder' (hw)\n"
        )
        encoders = parse_list_encoders_output(mock_out)
        self.assertEqual(len(encoders), 3)
        self.assertTrue(encoders[0].is_hardware)
        self.assertTrue(encoders[1].is_hardware)
        self.assertFalse(encoders[2].is_hardware)
        self.assertEqual(encoders[2].name, "c2.android.avc.encoder")

    def test_parse_scrcpy_version(self) -> None:
        v5 = parse_scrcpy_version("scrcpy 5.1 <https://github.com/Genymobile/scrcpy>")
        self.assertIsNotNone(v5)
        assert v5 is not None
        self.assertTrue(v5.supports_hwdec)

        v4 = parse_scrcpy_version("scrcpy 4.2")
        self.assertIsNotNone(v4)
        assert v4 is not None
        self.assertFalse(v4.supports_hwdec)


if __name__ == "__main__":
    unittest.main()
