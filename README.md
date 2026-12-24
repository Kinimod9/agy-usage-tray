<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Language-English-1f6feb?style=flat-square&labelColor=161b22" alt="English" height="24"></a>&nbsp;<a href="README.de.md"><img src="https://img.shields.io/badge/Deutsch-21262d?style=flat-square&labelColor=161b22" alt="Deutsch" height="24"></a>
</p>

<div align="center">

<img src="./assets/banner.svg" alt="agy-usage-tray — Windows 11 system tray popup for Google Antigravity CLI usage limits" width="100%">

<p>
  <img src="./assets/badge-python.svg" alt="Python 3" width="88" height="26">&nbsp;&nbsp;<img src="./assets/badge-windows.svg" alt="Windows 11" width="104" height="26">&nbsp;&nbsp;<img src="./assets/badge-agy.svg" alt="Antigravity CLI" width="122" height="26">&nbsp;&nbsp;<a href="LICENSE"><img src="./assets/badge-license.svg" alt="MIT License" width="107" height="26"></a>
</p>

<p>
  <sub><a href="#quick-start">Quick Start</a> · <a href="#how-it-works">How It Works</a> · <a href="#autostart-on-windows">Autostart</a> · <a href="#troubleshooting">Troubleshooting</a> · <a href="#files">Files</a></sub>
</p>

</div>

**Check your Google Antigravity CLI (`agy`) 5-hour and weekly usage limits right from the Windows 11 taskbar – on demand, without a console window and without background polling.**

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>📊 On-demand tray popup</h3>
      Left-click the tray icon to open a compact, frameless <b>Windows 11 dark-mode popup</b>
      with rounded corners, color-coded pill progress bars, model group tooltips
      (<code>ⓘ</code>) and local reset countdowns.<br><br>
      <a href="#how-it-works">→ How it works</a>
    </td>
    <td width="33%" valign="top">
      <h3>⚡ Zero background polling</h3>
      Runs <code>agy usage --json</code> silently (no console flash) <b>only when you ask for it</b>
      – on tray click, menu action or the <code>↻</code> button. Cached values appear
      immediately while fresh data loads in the background.<br><br>
      <a href="#quick-start">→ Quick start</a>
    </td>
    <td width="33%" valign="top">
      <h3>🔔 Tooltip &amp; low-limit alerts</h3>
      Hover the taskbar icon to see the <b>lowest active 5-hour percentage</b> and last update
      timestamp. Triggers a Windows tray notification automatically when an active 5-hour
      limit drops below 20%.<br><br>
      <a href="#status-colors">→ Status colors</a>
    </td>
  </tr>
</table>

*The popup UI, tray menu, tooltips, and error messages support **English and German** automatically based on your Windows system language (override anytime with `--lang en` or `--lang de`).*

<p align="center">
  <img src="./assets/screenshot-popup.png" alt="agy-usage-tray dark-mode usage popup on Windows 11" width="380">
  <br>
  <sub>Live Windows 11 dark-mode popup showing 5-hour and weekly limits with local reset countdowns.</sub>
</p>

## Contents

- [Quick Start](#quick-start)
- [How It Works](#how-it-works)
- [Status Colors](#status-colors)
- [Autostart on Windows](#autostart-on-windows)
- [Troubleshooting](#troubleshooting)
- [Files](#files)
- [About](#about)
- [License](#license)

## Quick Start

Requires **Windows 10/11**, **Python 3.10+**, and the **Google Antigravity CLI (`agy`)** installed (either in `PATH` or at `%LOCALAPPDATA%\agy\bin\agy.exe`).

```powershell
git clone https://github.com/Kinimod9/agy-usage-tray.git
cd agy-usage-tray

python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt

# Launch silently (no console window)
.\.venv\Scripts\pythonw.exe .\agy_tray.pyw
```

Once running, the Antigravity icon appears in the Windows notification area (system tray):
- **Left-click** the tray icon (or choose *Show / refresh limits* from the right-click menu) to open the popup and refresh your usage limits.
- Click **`↻`** in the popup header to trigger a fresh query at any time.
- Click anywhere outside the popup or press **`Esc`** to dismiss it.
- Right-click the tray icon and choose **`Quit`** to exit.

To override the automatic system language detection, pass `--lang en` or `--lang de`:

```powershell
.\.venv\Scripts\pythonw.exe .\agy_tray.pyw --lang en
.\.venv\Scripts\pythonw.exe .\agy_tray.pyw --lang de
```

To verify the tray and tkinter initialization without leaving the app running, pass `--smoke-test` (exits cleanly after 1.5 s):

```powershell
.\.venv\Scripts\python.exe .\agy_tray.pyw --smoke-test
```

## How It Works

```mermaid
flowchart LR
    T["Tray Icon<br>(pystray thread)"] -->|queue event| UI["Tkinter Main Loop<br>(UsagePopup)"]
    UI -->|shows cache immediately| P["Frameless Dark Popup<br>(DWM rounded corners)"]
    T -->|spawns worker| W["Background Thread<br>agy usage --json"]
    W -->|parsed groups| UI
    UI -->|updates| TT["Tray Tooltip &<br>Low-Limit Notification"]
```

- **Thread-safe architecture:** `pystray` runs detached while `tkinter` owns the main thread; all UI updates flow through a thread-safe `queue.Queue`.
- **Single in-flight request:** Repeated clicks while a query is already running will not spawn duplicate `agy` processes; only the latest request updates the UI.
- **Native Windows 11 polish:** Enables DPI awareness (`SetProcessDpiAwareness`), applies native rounded corners (`DwmSetWindowAttribute` / `DWMWCP_ROUND`), positions the popup cleanly above the taskbar near the cursor, and closes on outside clicks or `Esc`.
- **Icon fallback chain:** Uses the bundled `agy_icon.png` first, falls back to the local Antigravity desktop app icon (`%LOCALAPPDATA%\Programs\antigravity\resources\app.asar.unpacked\icon.ico`), and renders a clean fallback `"A"` badge if neither exists.

## Status Colors

| Remaining Quota | Popup Bar & Text | Meaning |
| :---: | :---: | :--- |
| **50% – 100%** | `#60A5FA` (Blue) | Healthy remaining quota |
| **20% – 49%** | `#F59E0B` (Amber) | Moderate remaining quota |
| **0% – 19%** | `#EF4444` (Red) | Low quota (triggers Windows notification on refresh) |
| **Disabled / Exhausted** | `#4B505A` (Muted grey) | Bucket disabled (e.g., weekly limit exhausted) |

## Autostart on Windows

To start `agy-usage-tray` automatically when you sign in to Windows:

1. Press `Win + R`, type `shell:startup`, and press Enter.
2. Create a shortcut pointing to your virtual environment's `pythonw.exe` with `agy_tray.pyw` as the argument:
   - **Target:** `"C:\path\to\agy-usage-tray\.venv\Scripts\pythonw.exe" "C:\path\to\agy-usage-tray\agy_tray.pyw"`
   - **Start in:** `C:\path\to\agy-usage-tray`

## Troubleshooting

| Symptom | Cause & Fix |
| :--- | :--- |
| Popup says `Executable 'agy' was not found in PATH ...` | Make sure `agy` is installed and available in `PATH` or at `%LOCALAPPDATA%\agy\bin\agy.exe`. |
| Popup shows `` `agy usage --json` failed `` | Run `agy usage --json` once in a terminal to verify you are signed in and the CLI returns valid JSON. |
| Tray icon is hidden in the overflow menu (`^`) | Drag the icon from the Windows taskbar overflow menu directly onto the taskbar, or pin it under *Settings → Personalization → Taskbar → Other system tray icons*. |
| App exits immediately when started with `pythonw.exe` | Run `.\.venv\Scripts\python.exe .\agy_tray.pyw` in PowerShell to see any Python traceback (usually missing `pystray` or `Pillow` in the active environment). |

## Files

| File | Purpose |
| :--- | :--- |
| [`agy_tray.pyw`](agy_tray.pyw) | Complete system tray app, `agy usage --json` runner/parser, and frameless Windows 11 dark-mode popup |
| [`agy_icon.png`](agy_icon.png) | Tray and popup header icon |
| [`requirements.txt`](requirements.txt) | Python dependencies (`pystray`, `Pillow`) |
| [`assets/`](assets/) | Dark-mode SVG banner, badges, and popup screenshot for this README |

## About

Built by [Kinimod9](https://github.com/Kinimod9) with the help of **Gemini Code Assist** (Google / Antigravity). Not affiliated with Google; product names are only used to describe compatibility.

## License

MIT – see [LICENSE](LICENSE).
