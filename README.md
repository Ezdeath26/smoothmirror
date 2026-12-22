![SmoothMirror Banner](assets/thumbnail.png)

# SmoothMirror

**SmoothMirror** is an ultra-stable, zero-overhead Windows desktop launcher for **universal Android** USB screen mirroring and crash-safe `.mkv` recording at **360p, 720p, and 1080p locked to 60 FPS**.

> **Zero Video Overhead:** SmoothMirror never decodes, resizes, or renders video frames in Python. All video decoding, rendering, audio forwarding, and input injection are handled natively by **scrcpy**.

---

## Thank You & Credits

A huge thank you to **Romain Vimont (`rom1v`)** and **Genymobile**, the creators and maintainers of **[scrcpy](https://github.com/Genymobile/scrcpy)**, which powers all video decoding, rendering, audio forwarding, and USB control under the hood.

SmoothMirror is an independent, zero-overhead launcher built around the official `scrcpy` binary.

---

## Supported Devices

**SmoothMirror works with ANY Android device** that supports USB Debugging, including:
- Samsung (Galaxy S, A, Z, Tab series)
- Google Pixel
- TECNO & Infinix
- RedMagic & ASUS / ROG Phone
- vivo & iQOO
- OPPO & OnePlus
- Huawei & Honor
- Lenovo / Legion Phone
- Motorola, Xiaomi, POCO, Nothing, Sony, and more

Hardware encoders (`(hw)`) are discovered dynamically per device via `scrcpy --list-encoders` (MediaTek, Qualcomm Snapdragon, Samsung Exynos, Unisoc, HiSilicon, etc.).

---

## Prerequisites — Enable USB Debugging (Universal Android Steps)

1. Open **Settings → About phone** (or **About device** / **Software information**).
2. Tap **Build number** (or your UI's OS/version number) **7 times** until you see *"You are now a developer!"*.
3. Open **Developer options** (usually under **System** or **Additional settings**).
4. Turn on **USB debugging**.

---

## Connect & Authorize Phone + Desktop

1. Plug your phone directly into your PC or laptop using a **data-capable USB cable** (avoid charge-only cables and unpowered USB hubs).
2. Unlock your phone screen and set the USB mode to **File Transfer / MTP** if it defaults to *Charging only*.
3. When the **"Allow USB debugging?"** popup appears on your phone, check **Always allow from this computer** and tap **Allow**.

---

## Installation (Windows)

1. Download **`SmoothMirror-Setup-x64.msi`** from [GitHub Releases](https://github.com/Ezdeath26/smoothmirror/releases).
2. Run the installer:
   - Keep the default install path (`%SystemDrive%\SmoothMirror\`, e.g., `C:\SmoothMirror`) or click **Browse** to choose **any drive letter or custom folder** (e.g., `D:\Apps\SmoothMirror`).
   - Optionally check **Android Platform-Tools** in Custom Setup if you also want `fastboot.exe` and standalone Android CLI tools (unchecked by default).
3. Launch **SmoothMirror** from the Desktop or Start Menu shortcut.

> **Windows SmartScreen Note:** Because `SmoothMirror-Setup-x64.msi` is an unsigned open-source release, Windows Defender SmartScreen may show *"Windows protected your PC / Unknown publisher"*. Click **More info → Run anyway**, and verify the SHA-256 checksum on the [Releases](https://github.com/Ezdeath26/smoothmirror/releases) page if desired.

### Pure-CMD Zero-Overhead Presets
You can also launch directly without Python or the GUI from the `presets\` folder:
- `presets\start_360p60.bat` — 360p @ 60 FPS (`--max-size=640 --max-fps=60 --video-bit-rate=3M`)
- `presets\start_720p60.bat` — 720p @ 60 FPS (`--max-size=1280 --max-fps=60 --video-bit-rate=8M`)
- `presets\start_1080p60.bat` — 1080p @ 60 FPS (`--max-size=1920 --max-fps=60 --video-bit-rate=14M`)

---

## Streaming with TikTok Live & OBS Studio

SmoothMirror works great for live-streaming mobile gameplay on **TikTok Live Studio** and **OBS Studio** (add a **Window Capture** source targeting the `SmoothMirror` window):

- **Tested Setup:** **POCO X6 Pro (Android 14)** playing **Call of Duty: Mobile (CODM)** and **Mobile Legends: Bang Bang (MLBB)** at **1080p @ 60 FPS**.
- **Why 60 FPS?** TikTok Live and OBS default to a **60 FPS cap**, so SmoothMirror's **60 FPS lock** (`--max-fps=60`) matches your stream output cleanly without wasted bandwidth or frame pacing mismatch.
- **1080p vs 720p:** **1080p @ 60 FPS** is recommended for the clearest, sharpest stream. If your phone or PC experiences lag or frame drops, switch to **720p @ 60 FPS**—optimal settings depend on your device's hardware.

---

## Universal Troubleshooting

| Symptom | Cause & Fix |
| :--- | :--- |
| **`unauthorized`** | Unlock your phone and tap **Allow** on the *"Allow USB debugging?"* RSA fingerprint prompt. |
| **`offline` / No device** | Try a different data-capable USB cable or a direct motherboard/laptop USB port; switch USB mode to **File Transfer (MTP)**; install the manufacturer's Windows USB driver if Device Manager shows a warning. |
| **`INJECT_EVENTS` / mouse control blocked** | A few Android skins add an extra toggle in **Developer options** (such as *"Disable permission monitoring"* or *"USB debugging (Security settings)"*). Enable it and reboot once if touch/mouse input is blocked. |
| **Static screen shows `< 60 FPS`** | Normal behavior: `scrcpy` uses variable frame rate and only emits frames when pixels change. Judge smoothness while scrolling or gaming. |
| **Micro-stutters or gray screen** | Set **Video Buffer** to `33 ms` (or `50 ms`), switch **Host Decoding (`--hwdec`)** to `disabled`, or test **Render Driver** (`opengl` / `direct3d`). |

---

## Building from Source & `.msi` Installer

```powershell
# Verify environment
python setup_check.py

# Run unit tests
python -m unittest discover -s tests -v

# Build self-contained SmoothMirror-Setup-x64.msi (requires WiX Toolset v4/v5)
powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1
```

## Author & Support

**Ezdeath26** — [https://github.com/Ezdeath26](https://github.com/Ezdeath26)
Repository: [https://github.com/Ezdeath26/smoothmirror](https://github.com/Ezdeath26/smoothmirror)
Community Feedback & Device Results: [GitHub Discussions](https://github.com/Ezdeath26/smoothmirror/discussions)

If SmoothMirror helps your stream or workflow, you can support the project via PayPal / Buy Me a Coffee:
- **PayPal:** [https://paypal.me/jmaposaga22](https://paypal.me/jmaposaga22)

