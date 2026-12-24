"""Leichtgewichtige Windows-11-System-Tray-App für `agy usage --json`.

Führt `agy usage --json` ausschließlich auf ausdrücklichen Nutzerwunsch aus
(Linksklick auf das Tray-Icon, Menüpunkt oder Schaltfläche im Popup).
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime
import json
import locale
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import font as tkfont
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageTk
import pystray

# ---------------------------------------------------------------------------
# Konstanten & Minimalistisches Antigravity Dark Theme
# ---------------------------------------------------------------------------
APP_TITLE = "Antigravity Usage"
POPUP_WIDTH = 340
CARD_WRAP_WIDTH = 286
ICON_PNG_PATH = Path(__file__).with_name("agy_icon.png")
FALLBACK_ICO_PATH = (
    Path.home()
    / "AppData"
    / "Local"
    / "Programs"
    / "antigravity"
    / "resources"
    / "app.asar.unpacked"
    / "icon.ico"
)

BG_ROOT = "#0F1012"
BORDER_OUTER = "#26282E"
BG_CARD = "#17181C"
BORDER_CARD = "#26282E"
BG_TRACK = "#25272D"
BG_BUTTON = "#17181C"
BG_BUTTON_HOVER = "#25272D"
BG_BUTTON_DISABLED = "#131417"

TEXT_PRIMARY = "#ECEEF2"
TEXT_SECONDARY = "#8A8F98"
TEXT_MUTED = "#6B707A"

COLOR_DISABLED = "#4B505A"
COLOR_ERROR = "#EF4444"

WINDOW_SORT_ORDER = {"5h": 0, "weekly": 1}

SUPPORTED_LANGS = ("en", "de")
_ACTIVE_LANG: str = "en"

STRINGS: dict[str, dict[str, Any]] = {
    "en": {
        "window_labels": {
            "5h": "5-Hour Limit",
            "weekly": "Weekly Limit",
        },
        "err_agy_not_found": "Executable 'agy' was not found in PATH or at {fallback}.",
        "err_timeout": "`agy usage --json` did not respond after {timeout} seconds.",
        "err_start_agy": "Failed to start `agy`: {exc}",
        "err_exit_code": "exit code {code}",
        "err_cmd_failed": "`agy usage --json` failed: {detail}",
        "err_no_output": "`agy usage --json` returned no output.",
        "err_invalid_json": "Invalid JSON output from `agy`: {exc}",
        "err_unexpected_format": "Unexpected response format from `agy usage --json`.",
        "err_status_unknown": "UNKNOWN",
        "err_bad_status": "`agy usage --json` reported status '{status}'.",
        "err_no_groups": "No model groups found in the JSON response.",
        "unknown_group": "Unknown Group",
        "reset_disabled": "Disabled (weekly limit exhausted)",
        "reset_unused": "Unused (no active reset)",
        "reset_today": "Reset: today, {time}",
        "reset_tomorrow": "Reset: tomorrow, {time}",
        "reset_date": "Reset: {date}, {time}",
        "reset_in": "{base} (in {duration})",
        "tooltip_initial": "Antigravity Usage — Click to check",
        "tooltip_updated": "Antigravity Usage (5h min: {pct})\nUpdated: {stamp}",
        "no_limit_data": "No limit data available.",
        "loading_limits": "Loading limits...",
        "footer_refreshing": "Updated: {stamp} · refreshing...",
        "footer_loading": "Updated: loading...",
        "footer_ready": "Updated: {stamp}",
        "error_title": "Query failed",
        "inactive": "Inactive",
        "menu_show_refresh": "Show / refresh limits",
        "menu_quit": "Quit",
        "notify_low_limit": "Lowest active limit at {pct}%.",
    },
    "de": {
        "window_labels": {
            "5h": "5-Stunden-Limit",
            "weekly": "Wochenlimit",
        },
        "err_agy_not_found": (
            "Die ausführbare Datei 'agy' wurde nicht im PATH oder unter "
            "{fallback} gefunden."
        ),
        "err_timeout": "`agy usage --json` hat nach {timeout} Sekunden nicht geantwortet.",
        "err_start_agy": "Fehler beim Starten von `agy`: {exc}",
        "err_exit_code": "Exit-Code {code}",
        "err_cmd_failed": "`agy usage --json` fehlgeschlagen: {detail}",
        "err_no_output": "`agy usage --json` hat keine Ausgabe geliefert.",
        "err_invalid_json": "Ungültige JSON-Ausgabe von `agy`: {exc}",
        "err_unexpected_format": "Unerwartetes Antwortformat von `agy usage --json`.",
        "err_status_unknown": "UNBEKANNT",
        "err_bad_status": "`agy usage --json` meldete Status '{status}'.",
        "err_no_groups": "Keine Modellgruppen in der JSON-Antwort gefunden.",
        "unknown_group": "Unbekannte Gruppe",
        "reset_disabled": "Deaktiviert (Wochenlimit erschöpft)",
        "reset_unused": "Noch ungenutzt (kein aktiver Reset)",
        "reset_today": "Reset: heute, {time}",
        "reset_tomorrow": "Reset: morgen, {time}",
        "reset_date": "Reset: {date}, {time}",
        "reset_in": "{base} (in {duration})",
        "tooltip_initial": "Antigravity Usage — Klick zum Abfragen",
        "tooltip_updated": "Antigravity Usage (5h Min: {pct})\nAktualisiert: {stamp}",
        "no_limit_data": "Keine Limit-Daten vorhanden.",
        "loading_limits": "Lade Limits...",
        "footer_refreshing": "Stand: {stamp} · aktualisiere...",
        "footer_loading": "Stand: Abfrage läuft...",
        "footer_ready": "Stand: {stamp}",
        "error_title": "Abfrage fehlgeschlagen",
        "inactive": "Inaktiv",
        "menu_show_refresh": "Limits anzeigen / aktualisieren",
        "menu_quit": "Beenden",
        "notify_low_limit": "Niedrigstes aktives Limit bei {pct}%.",
    },
}


def detect_system_language() -> str:
    """Erkennt die Windows-Systemsprache ('de' bei deutschem Locale, sonst 'en')."""
    try:
        buf = ctypes.create_unicode_buffer(85)
        if ctypes.windll.kernel32.GetUserDefaultLocaleName(buf, len(buf)):
            if buf.value.lower().startswith("de"):
                return "de"
            return "en"
    except Exception:
        pass
    try:
        lang_code = (locale.getlocale()[0] or "").lower()
        if lang_code.startswith("de"):
            return "de"
    except Exception:
        pass
    return "en"


def normalize_language(lang: str | None) -> str:
    """Normalisiert einen Sprachcode auf 'en' oder 'de'."""
    if lang:
        cleaned = lang.strip().lower()
        if cleaned in SUPPORTED_LANGS:
            return cleaned
        if cleaned.startswith("de"):
            return "de"
        return "en"
    return _ACTIVE_LANG


def set_language(lang: str | None) -> str:
    """Setzt die aktive UI-Sprache (auto-detect bei None) und gibt sie zurück."""
    global _ACTIVE_LANG
    resolved = normalize_language(lang) if lang is not None else detect_system_language()
    _ACTIVE_LANG = resolved
    return resolved


def _t(key: str, lang: str | None = None, **kwargs: Any) -> str:
    active = normalize_language(lang)
    template = str(STRINGS[active][key])
    return template.format(**kwargs) if kwargs else template

SPI_GETWORKAREA = 0x0030
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2
VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
VK_MBUTTON = 0x04
VK_ESCAPE = 0x1B

_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32
_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.GetParent.argtypes = [wintypes.HWND]
_user32.GetParent.restype = wintypes.HWND
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
_user32.AttachThreadInput.restype = wintypes.BOOL
_user32.SetForegroundWindow.argtypes = [wintypes.HWND]
_user32.SetForegroundWindow.restype = wintypes.BOOL
_user32.BringWindowToTop.argtypes = [wintypes.HWND]
_user32.BringWindowToTop.restype = wintypes.BOOL
_user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
_user32.GetAsyncKeyState.restype = ctypes.c_short
_kernel32.GetCurrentThreadId.restype = wintypes.DWORD


# ---------------------------------------------------------------------------
# DPI-Awareness & Win32-Hilfsfunktionen
# ---------------------------------------------------------------------------
def enable_dpi_awareness() -> None:
    """Aktiviert Per-Monitor/System DPI-Awareness unter Windows."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def apply_rounded_corners(window: tk.Misc) -> None:
    """Aktiviert abgerundete Windows-11-Ecken per DwmSetWindowAttribute."""
    try:
        preference = ctypes.c_int(DWMWCP_ROUND)
        parent_hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        for hwnd in {parent_hwnd, window.winfo_id()}:
            if hwnd:
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    wintypes.HWND(hwnd),
                    DWMWA_WINDOW_CORNER_PREFERENCE,
                    ctypes.byref(preference),
                    ctypes.sizeof(preference),
                )
    except Exception:
        pass


def get_work_area() -> tuple[int, int, int, int]:
    """Liefert (left, top, right, bottom) des nutzbaren Desktop-Arbeitsbereichs."""
    rect = wintypes.RECT()
    try:
        ok = ctypes.windll.user32.SystemParametersInfoW(
            SPI_GETWORKAREA, 0, ctypes.byref(rect), 0
        )
        if ok:
            return rect.left, rect.top, rect.right, rect.bottom
    except Exception:
        pass
    return 0, 0, 1920, 1040


def get_cursor_pos() -> tuple[int, int] | None:
    """Liefert die aktuelle Mauszeigerposition auf dem Bildschirm."""
    pt = wintypes.POINT()
    try:
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            return pt.x, pt.y
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Datenabruf, Parsing & Formatierung
# ---------------------------------------------------------------------------
_AGY_EXE_CACHE: str | None = None


def resolve_agy_executable(lang: str | None = None) -> str:
    """Sucht den Pfad zu `agy.exe` (mit In-Memory-Cache)."""
    global _AGY_EXE_CACHE
    if _AGY_EXE_CACHE and Path(_AGY_EXE_CACHE).is_file():
        return _AGY_EXE_CACHE
    found = shutil.which("agy")
    if found:
        _AGY_EXE_CACHE = found
        return found
    fallback = Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe"
    if fallback.is_file():
        _AGY_EXE_CACHE = str(fallback)
        return _AGY_EXE_CACHE
    raise FileNotFoundError(_t("err_agy_not_found", lang, fallback=fallback))


def fetch_usage_data(
    timeout_seconds: int = 30,
    lang: str | None = None,
) -> dict[str, Any]:
    """Führt `agy usage --json` ohne Konsolenfenster aus und gibt das JSON zurück."""
    agy_exe = resolve_agy_executable(lang=lang)
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    startupinfo = None
    if hasattr(subprocess, "STARTUPINFO"):
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= getattr(subprocess, "STARTF_USESHOWWINDOW", 0)
        startupinfo.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
    try:
        proc = subprocess.run(
            [agy_exe, "usage", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            creationflags=creationflags,
            startupinfo=startupinfo,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(_t("err_timeout", lang, timeout=timeout_seconds)) from exc
    except OSError as exc:
        raise RuntimeError(_t("err_start_agy", lang, exc=exc)) from exc

    stdout = (proc.stdout or "").strip()
    stderr = (proc.stderr or "").strip()
    if proc.returncode != 0:
        detail = stderr or stdout or _t("err_exit_code", lang, code=proc.returncode)
        raise RuntimeError(_t("err_cmd_failed", lang, detail=detail))

    if not stdout:
        raise RuntimeError(_t("err_no_output", lang))

    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(_t("err_invalid_json", lang, exc=exc)) from exc

    if not isinstance(payload, dict):
        raise RuntimeError(_t("err_unexpected_format", lang))

    status = payload.get("status")
    groups = payload.get("command", {}).get("data", {}).get("groups")
    if status != "SUCCESS" and not isinstance(groups, list):
        raise RuntimeError(
            _t(
                "err_bad_status",
                lang,
                status=status or _t("err_status_unknown", lang),
            )
        )
    if not isinstance(groups, list):
        raise RuntimeError(_t("err_no_groups", lang))

    return payload


def _parse_percent(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    return max(0, min(100, int(round(numeric * 100))))


def parse_usage_payload(
    payload: dict[str, Any],
    lang: str | None = None,
) -> list[dict[str, Any]]:
    """Extrahiert Modellgruppen mit sortierten Limit-Buckets aus dem JSON-Payload."""
    active_lang = normalize_language(lang)
    window_labels: dict[str, str] = STRINGS[active_lang]["window_labels"]
    raw_groups = payload.get("command", {}).get("data", {}).get("groups", [])
    if not isinstance(raw_groups, list):
        return []

    parsed_groups: list[dict[str, Any]] = []
    for raw_group in raw_groups:
        if not isinstance(raw_group, dict):
            continue
        name = str(raw_group.get("name") or _t("unknown_group", active_lang)).strip()
        desc = str(raw_group.get("description") or "").strip()
        if desc.startswith("Models within this group: "):
            desc = desc[len("Models within this group: ") :].strip()

        raw_buckets = raw_group.get("buckets") or []
        buckets: list[dict[str, Any]] = []
        for idx, raw_bucket in enumerate(raw_buckets):
            if not isinstance(raw_bucket, dict):
                continue
            window = str(raw_bucket.get("window") or "").strip().lower()
            disabled = bool(raw_bucket.get("disabled", False))
            percent = _parse_percent(raw_bucket.get("remaining_fraction"))
            reset_raw = raw_bucket.get("reset_time")
            reset_time = str(reset_raw).strip() if reset_raw is not None else ""
            label = window_labels.get(
                window, str(raw_bucket.get("name") or window or "Limit").strip()
            )
            buckets.append(
                {
                    "id": str(raw_bucket.get("id") or ""),
                    "window": window,
                    "label": label,
                    "disabled": disabled,
                    "percent": percent,
                    "reset_time": reset_time,
                    "_sort_key": (WINDOW_SORT_ORDER.get(window, 99), idx),
                }
            )

        buckets.sort(key=lambda item: item["_sort_key"])
        for item in buckets:
            item.pop("_sort_key", None)

        parsed_groups.append(
            {
                "name": name,
                "description": desc,
                "buckets": buckets,
            }
        )
    return parsed_groups


def compute_min_5h_percent(groups: list[dict[str, Any]]) -> int | None:
    """Ermittelt den niedrigsten verbleibenden 5h-Prozentwert aktiver Buckets."""
    active_5h: list[int] = []
    active_fallback: list[int] = []
    for group in groups:
        for bucket in group.get("buckets", []):
            if bucket.get("disabled"):
                continue
            percent = bucket.get("percent")
            if percent is None:
                continue
            active_fallback.append(percent)
            if bucket.get("window") == "5h":
                active_5h.append(percent)

    if active_5h:
        return min(active_5h)
    if active_fallback:
        return min(active_fallback)
    return None


def _format_duration_short(total_seconds: int, lang: str | None = None) -> str:
    active_lang = normalize_language(lang)
    minutes_total = max(1, total_seconds // 60)
    days, rem_minutes = divmod(minutes_total, 24 * 60)
    hours, minutes = divmod(rem_minutes, 60)
    if active_lang == "de":
        if days > 0:
            return f"{days} T. {hours} Std."
        if hours > 0:
            return f"{hours} Std. {minutes} Min."
        return f"{minutes} Min."
    if days > 0:
        return f"{days}d {hours}h"
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def format_reset_time(
    iso_str: str | None,
    disabled: bool = False,
    now_local: datetime | None = None,
    lang: str | None = None,
) -> str:
    """Formatiert die ISO-8601-UTC-Reset-Zeit als kompakte lokale Zeitangabe."""
    active_lang = normalize_language(lang)
    if disabled:
        return _t("reset_disabled", active_lang)

    cleaned = (iso_str or "").strip()
    if not cleaned:
        return _t("reset_unused", active_lang)

    try:
        normalized = cleaned[:-1] + "+00:00" if cleaned.endswith("Z") else cleaned
        dt_utc = datetime.fromisoformat(normalized)
        dt_local = dt_utc.astimezone()
    except ValueError:
        return f"Reset: {cleaned}"

    ref = now_local.astimezone() if now_local else datetime.now().astimezone()
    day_diff = (dt_local.date() - ref.date()).days
    if active_lang == "de":
        time_part = dt_local.strftime("%H:%M Uhr")
        date_part = dt_local.strftime("%d.%m.%Y")
    else:
        time_part = dt_local.strftime("%H:%M")
        date_part = dt_local.strftime("%Y-%m-%d")

    if day_diff == 0:
        base = _t("reset_today", active_lang, time=time_part)
    elif day_diff == 1:
        base = _t("reset_tomorrow", active_lang, time=time_part)
    else:
        base = _t("reset_date", active_lang, date=date_part, time=time_part)

    remaining_seconds = int((dt_local - ref).total_seconds())
    if remaining_seconds > 0:
        return _t(
            "reset_in",
            active_lang,
            base=base,
            duration=_format_duration_short(remaining_seconds, active_lang),
        )
    return base


def color_for_percent(
    percent: int | None,
    disabled: bool = False,
    for_popup: bool = False,
) -> str:
    """Gibt die Statusfarbe für Prozentwert & Kontext zurück."""
    if disabled or percent is None:
        return COLOR_DISABLED
    if percent >= 50:
        return "#60A5FA" if for_popup else "#2EA043"
    if percent >= 20:
        return "#F59E0B" if for_popup else "#D29922"
    return "#EF4444" if for_popup else "#D93025"


def format_tooltip(
    min_5h_percent: int | None,
    updated_at: datetime | None,
    lang: str | None = None,
) -> str:
    """Erzeugt den Win32-kompatiblen Hover-Tooltip (max. 127 Zeichen)."""
    active_lang = normalize_language(lang)
    if updated_at is None:
        return _t("tooltip_initial", active_lang)

    pct_text = f"{min_5h_percent}%" if min_5h_percent is not None else "--"
    stamp_fmt = "%d.%m.%Y %H:%M:%S" if active_lang == "de" else "%Y-%m-%d %H:%M:%S"
    stamp = updated_at.strftime(stamp_fmt)
    tooltip = _t("tooltip_updated", active_lang, pct=pct_text, stamp=stamp)
    return tooltip[:120]


# ---------------------------------------------------------------------------
# 64x64 Tray-Icon-Erzeugung mit Pillow (Antigravity-Logo + Status-Badge)
# ---------------------------------------------------------------------------
def _load_bold_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for font_name in ("segoeuib.ttf", "arialbd.ttf", "SegoeUI-Bold.ttf"):
        try:
            return ImageFont.truetype(font_name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _load_agy_logo_rgba(size: int) -> Image.Image | None:
    """Lädt das Antigravity-Symbol als RGBA-Bild in der gewünschten Größe."""
    for candidate in (ICON_PNG_PATH, FALLBACK_ICO_PATH):
        if not candidate.is_file():
            continue
        try:
            with Image.open(candidate) as raw:
                if candidate.suffix.lower() == ".ico" and "sizes" in raw.info:
                    best = max(raw.info["sizes"], key=lambda s: s[0] * s[1])
                    raw.size = best
                rgba = raw.convert("RGBA")
                return rgba.resize((size, size), Image.Resampling.LANCZOS)
        except Exception:
            continue
    return None


def create_tray_icon_image(_percent: int | None = None) -> Image.Image:
    """Rendert ein 64x64-RGBA-Tray-Icon: volles Antigravity-Logo ohne Hintergrund."""
    hi_size = 256
    img = Image.new("RGBA", (hi_size, hi_size), (0, 0, 0, 0))

    logo_size = 248
    logo = _load_agy_logo_rgba(logo_size)
    if logo is not None:
        offset = (hi_size - logo_size) // 2
        img.alpha_composite(logo, (offset, offset))
    else:
        draw = ImageDraw.Draw(img)
        fallback_font = _load_bold_font(160)
        draw.text((48, 32), "A", font=fallback_font, fill="#60A5FA")

    return img.resize((64, 64), Image.Resampling.LANCZOS)


# ---------------------------------------------------------------------------
# Minimalistisches Antigravity-Popup (Windows 11)
# ---------------------------------------------------------------------------
def _pick_ui_font(root: tk.Misc) -> str:
    """Wählt unter Windows 11 bevorzugt 'Segoe UI Variable' oder 'Segoe UI'."""
    try:
        available = set(tkfont.families(root))
    except tk.TclError:
        return "Segoe UI"
    for candidate in ("Segoe UI Variable Text", "Segoe UI Variable", "Segoe UI"):
        if candidate in available:
            return candidate
    return "Segoe UI"


def _draw_pill(
    canvas: tk.Canvas, width: int, height: int, fill_color: str
) -> None:
    """Zeichnet eine abgerundete Pill-Form (exakt von 0 bis width)."""
    if width <= 0 or height <= 0:
        return
    if width <= height:
        canvas.create_oval(0, 0, width, height, fill=fill_color, outline="")
        return
    r = height / 2
    canvas.create_oval(0, 0, height, height, fill=fill_color, outline="")
    canvas.create_oval(width - height, 0, width, height, fill=fill_color, outline="")
    canvas.create_rectangle(r, 0, width - r, height, fill=fill_color, outline="")


class _HoverTooltip:
    """Dezenter Dark-Tooltip beim Hovern über Gruppennamen."""

    def __init__(self, widget: tk.Widget, text: str, font_family: str) -> None:
        self.widget = widget
        self.text = text
        self.font_family = font_family
        self._tip: tk.Toplevel | None = None
        widget.bind("<Enter>", self._show, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<Destroy>", self._hide, add="+")

    def _show(self, _event: tk.Event[Any] | None = None) -> None:
        if self._tip is not None or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 4
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        except tk.TclError:
            return
        tip = tk.Toplevel(self.widget)
        tip.withdraw()
        tip.overrideredirect(True)
        tip.attributes("-topmost", True)
        tip.configure(bg=BORDER_CARD)
        lbl = tk.Label(
            tip,
            text=self.text,
            bg="#1E2026",
            fg=TEXT_SECONDARY,
            font=(self.font_family, 8),
            justify="left",
            wraplength=280,
            padx=8,
            pady=5,
        )
        lbl.pack(padx=1, pady=1)
        tip.update_idletasks()
        tip.geometry(f"+{x}+{y}")
        tip.deiconify()
        self._tip = tip

    def _hide(self, _event: tk.Event[Any] | None = None) -> None:
        if self._tip is not None:
            try:
                self._tip.destroy()
            except tk.TclError:
                pass
            self._tip = None


class UsagePopup:
    """Kompaktes, rahmenloses Dark-Theme-Popup über der Windows-Taskleiste."""

    def __init__(
        self,
        root: tk.Tk,
        on_refresh_click: Any,
        lang: str | None = None,
    ) -> None:
        self.root = root
        self.on_refresh_click = on_refresh_click
        self.lang = normalize_language(lang)
        self.font_family = _pick_ui_font(root)
        self.window: tk.Toplevel | None = None
        self.body_frame: tk.Frame | None = None
        self.footer_label: tk.Label | None = None
        self.refresh_canvas: tk.Canvas | None = None
        self._refresh_enabled = True
        self._refresh_hovered = False
        self._header_logo: ImageTk.PhotoImage | None = None
        self._visible: bool = False
        self._watch_id: str | None = None
        self._prev_mouse_down: bool = False
        self._opened_at: float = 0.0
        self._anchor_cursor: tuple[int, int] | None = None

    def is_visible(self) -> bool:
        if not self._visible or self.window is None:
            return False
        try:
            return bool(self.window.winfo_exists())
        except tk.TclError:
            return False

    def show_loading(
        self,
        anchor_cursor: tuple[int, int] | None = None,
        cached_groups: list[dict[str, Any]] | None = None,
        cached_at: datetime | None = None,
    ) -> None:
        """Öffnet das Popup sofort (mit Cache-Ansicht falls vorhanden) während des Ladens."""
        self._anchor_cursor = anchor_cursor or get_cursor_pos()
        self._ensure_window()
        assert self.body_frame is not None

        if cached_groups is not None:
            self._clear_body()
            if not cached_groups:
                tk.Label(
                    self.body_frame,
                    text=_t("no_limit_data", self.lang),
                    bg=BG_ROOT,
                    fg=TEXT_SECONDARY,
                    font=(self.font_family, 9),
                    pady=14,
                ).pack(fill="x")
            else:
                for idx, group in enumerate(cached_groups):
                    bottom_pad = 8 if idx < len(cached_groups) - 1 else 0
                    self._render_group_card(self.body_frame, group, bottom_pad)
            if self.footer_label is not None:
                stamp = cached_at.strftime("%H:%M:%S") if cached_at else "--:--:--"
                self.footer_label.config(
                    text=_t("footer_refreshing", self.lang, stamp=stamp)
                )
        else:
            self._clear_body()
            tk.Label(
                self.body_frame,
                text=_t("loading_limits", self.lang),
                bg=BG_ROOT,
                fg=TEXT_SECONDARY,
                font=(self.font_family, 9),
                anchor="w",
                pady=16,
            ).pack(fill="x")
            if self.footer_label is not None:
                self.footer_label.config(text=_t("footer_loading", self.lang))

        self._set_refresh_enabled(False)
        self._reposition_and_focus()

    def show_error(self, message: str) -> None:
        """Zeigt eine Fehlermeldung im Popup an (falls das Popup offen ist)."""
        if not self.is_visible():
            return
        self._clear_body()
        assert self.body_frame is not None

        card = tk.Frame(
            self.body_frame,
            bg=BG_CARD,
            highlightthickness=1,
            highlightbackground=BORDER_CARD,
            padx=12,
            pady=10,
        )
        card.pack(fill="x", pady=(0, 6))

        tk.Label(
            card,
            text=_t("error_title", self.lang),
            bg=BG_CARD,
            fg=COLOR_ERROR,
            font=(self.font_family, 9, "bold"),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            card,
            text=message,
            bg=BG_CARD,
            fg=TEXT_SECONDARY,
            font=(self.font_family, 8),
            justify="left",
            wraplength=CARD_WRAP_WIDTH,
            anchor="w",
            pady=4,
        ).pack(fill="x")

        self._set_footer_ready(updated_at=None)
        self._reposition_and_focus()

    def show_usage(self, groups: list[dict[str, Any]], updated_at: datetime) -> None:
        """Rendert alle Modellgruppen mit Pill-Fortschrittsbalken und Reset-Zeiten."""
        if not self.is_visible():
            return
        self._clear_body()
        assert self.body_frame is not None

        if not groups:
            tk.Label(
                self.body_frame,
                text=_t("no_limit_data", self.lang),
                bg=BG_ROOT,
                fg=TEXT_SECONDARY,
                font=(self.font_family, 9),
                pady=14,
            ).pack(fill="x")
        else:
            for idx, group in enumerate(groups):
                bottom_pad = 8 if idx < len(groups) - 1 else 0
                self._render_group_card(self.body_frame, group, bottom_pad)

        self._set_footer_ready(updated_at=updated_at)
        self._reposition_and_focus()

    def close(self) -> None:
        """Versteckt das Popup sofort zur schnellen Wiederverwendung."""
        self._visible = False
        if self._watch_id and self.window and self.window.winfo_exists():
            try:
                self.window.after_cancel(self._watch_id)
            except tk.TclError:
                pass
        self._watch_id = None

        if self.window is not None:
            try:
                if self.window.winfo_exists():
                    self.window.attributes("-alpha", 0.0)
                    self.window.withdraw()
            except tk.TclError:
                pass

    def destroy(self) -> None:
        """Zerstört das Popup-Fenster beim Beenden der App."""
        self.close()
        if self.window is not None:
            try:
                if self.window.winfo_exists():
                    self.window.destroy()
            except tk.TclError:
                pass
        self.window = None
        self.body_frame = None
        self.footer_label = None
        self.refresh_canvas = None

    def _ensure_window(self) -> None:
        if self.window is not None:
            try:
                if self.window.winfo_exists():
                    return
            except tk.TclError:
                pass

        win = tk.Toplevel(self.root)
        win.withdraw()
        win.attributes("-alpha", 0.0)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=BORDER_OUTER)

        container = tk.Frame(win, bg=BG_ROOT, padx=14, pady=12)
        container.pack(fill="both", expand=True, padx=1, pady=1)

        header = tk.Frame(container, bg=BG_ROOT)
        header.pack(fill="x", pady=(0, 10))

        logo_img = _load_agy_logo_rgba(18)
        if logo_img is not None:
            self._header_logo = ImageTk.PhotoImage(logo_img, master=win)
            tk.Label(
                header,
                image=self._header_logo,
                bg=BG_ROOT,
                bd=0,
            ).pack(side="left", padx=(0, 8))

        tk.Label(
            header,
            text=APP_TITLE,
            bg=BG_ROOT,
            fg=TEXT_PRIMARY,
            font=(self.font_family, 10, "bold"),
            anchor="w",
        ).pack(side="left")

        refresh_btn = tk.Canvas(
            header,
            width=26,
            height=26,
            bg=BG_ROOT,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        refresh_btn.pack(side="right")
        refresh_btn.bind("<Enter>", self._on_refresh_enter)
        refresh_btn.bind("<Leave>", self._on_refresh_leave)
        refresh_btn.bind("<Button-1>", self._on_refresh_press)

        body = tk.Frame(container, bg=BG_ROOT)
        body.pack(fill="both", expand=True)

        footer = tk.Frame(container, bg=BG_ROOT)
        footer.pack(fill="x", pady=(10, 0))

        footer_lbl = tk.Label(
            footer,
            text="",
            bg=BG_ROOT,
            fg=TEXT_MUTED,
            font=(self.font_family, 8),
            anchor="w",
        )
        footer_lbl.pack(side="left")

        win.bind("<Escape>", lambda _e: self.close())

        self.window = win
        self.body_frame = body
        self.footer_label = footer_lbl
        self.refresh_canvas = refresh_btn
        self._draw_refresh_button()

        win.update_idletasks()
        apply_rounded_corners(win)

    def _draw_refresh_button(self) -> None:
        c = self.refresh_canvas
        if c is None or not c.winfo_exists():
            return
        c.delete("all")
        if self._refresh_enabled:
            bg = BG_BUTTON_HOVER if self._refresh_hovered else BG_BUTTON
            fg = TEXT_PRIMARY
            outline = BORDER_CARD
        else:
            bg = BG_BUTTON_DISABLED
            fg = TEXT_MUTED
            outline = BG_BUTTON_DISABLED
        c.create_oval(1, 1, 25, 25, fill=bg, outline=outline, width=1)
        c.create_text(
            13,
            13,
            text="↻",
            fill=fg,
            font=(self.font_family, 10, "bold"),
        )

    def _set_refresh_enabled(self, enabled: bool) -> None:
        self._refresh_enabled = enabled
        if self.refresh_canvas is not None and self.refresh_canvas.winfo_exists():
            self.refresh_canvas.config(cursor="hand2" if enabled else "arrow")
        self._draw_refresh_button()

    def _on_refresh_enter(self, _event: tk.Event[Any]) -> None:
        self._refresh_hovered = True
        self._draw_refresh_button()

    def _on_refresh_leave(self, _event: tk.Event[Any]) -> None:
        self._refresh_hovered = False
        self._draw_refresh_button()

    def _on_refresh_press(self, _event: tk.Event[Any]) -> None:
        if self._refresh_enabled:
            self.on_refresh_click()

    def _clear_body(self) -> None:
        if self.body_frame is None:
            return
        for child in self.body_frame.winfo_children():
            child.destroy()

    def _set_footer_ready(self, updated_at: datetime | None) -> None:
        if self.footer_label is not None:
            stamp = updated_at.strftime("%H:%M:%S") if updated_at is not None else "--:--:--"
            self.footer_label.config(
                text=_t("footer_ready", self.lang, stamp=stamp)
            )
        self._set_refresh_enabled(True)

    def _render_group_card(
        self, parent: tk.Frame, group: dict[str, Any], bottom_pad: int
    ) -> None:
        card = tk.Frame(
            parent,
            bg=BG_CARD,
            highlightthickness=1,
            highlightbackground=BORDER_CARD,
            padx=12,
            pady=10,
        )
        card.pack(fill="x", pady=(0, bottom_pad))

        title_row = tk.Frame(card, bg=BG_CARD)
        title_row.pack(fill="x", pady=(0, 8))

        title_lbl = tk.Label(
            title_row,
            text=group["name"],
            bg=BG_CARD,
            fg=TEXT_PRIMARY,
            font=(self.font_family, 9, "bold"),
            anchor="w",
        )
        title_lbl.pack(side="left")

        desc = (group.get("description") or "").strip()
        if desc:
            info_lbl = tk.Label(
                title_row,
                text="ⓘ",
                bg=BG_CARD,
                fg=TEXT_MUTED,
                font=(self.font_family, 8),
                padx=5,
            )
            info_lbl.pack(side="left")
            _HoverTooltip(title_lbl, desc, self.font_family)
            _HoverTooltip(info_lbl, desc, self.font_family)

        for b_idx, bucket in enumerate(group.get("buckets", [])):
            self._render_bucket_row(card, bucket, is_first=(b_idx == 0))

    def _render_bucket_row(
        self, parent: tk.Frame, bucket: dict[str, Any], is_first: bool
    ) -> None:
        disabled = bool(bucket.get("disabled", False))
        percent = bucket.get("percent")
        status_color = color_for_percent(percent, disabled=disabled, for_popup=True)

        row_top = tk.Frame(parent, bg=BG_CARD)
        row_top.pack(fill="x", pady=(0 if is_first else 9, 4))

        tk.Label(
            row_top,
            text=bucket["label"],
            bg=BG_CARD,
            fg=TEXT_SECONDARY,
            font=(self.font_family, 8),
            anchor="w",
        ).pack(side="left")

        if disabled:
            pct_text = _t("inactive", self.lang)
        elif percent is None:
            pct_text = "--"
        else:
            pct_text = f"{percent}%"

        tk.Label(
            row_top,
            text=pct_text,
            bg=BG_CARD,
            fg=status_color,
            font=(self.font_family, 8, "bold"),
            anchor="e",
        ).pack(side="right")

        canvas = tk.Canvas(
            parent,
            height=6,
            bg=BG_CARD,
            highlightthickness=0,
            bd=0,
        )
        canvas.pack(fill="x")

        def _on_bar_configure(
            event: tk.Event[Any],
            c: tk.Canvas = canvas,
            pct: int | None = percent,
            is_disabled: bool = disabled,
            color: str = status_color,
        ) -> None:
            w = event.width
            h = event.height
            c.delete("all")
            if w <= 2 or h <= 0:
                return
            _draw_pill(c, w, h, BG_TRACK)
            if not is_disabled and pct is not None and pct > 0:
                fill_width = round(w * pct / 100)
                if fill_width > 0:
                    _draw_pill(c, min(w, fill_width), h, color)

        canvas.bind("<Configure>", _on_bar_configure)

        reset_text = format_reset_time(
            bucket.get("reset_time"), disabled=disabled, lang=self.lang
        )
        tk.Label(
            parent,
            text=reset_text,
            bg=BG_CARD,
            fg=TEXT_MUTED,
            font=(self.font_family, 8),
            anchor="w",
        ).pack(fill="x", pady=(4, 0))

    def _get_popup_hwnd(self) -> int:
        assert self.window is not None
        wid = self.window.winfo_id()
        try:
            parent = _user32.GetParent(wintypes.HWND(wid))
            return int(parent or wid)
        except Exception:
            return int(wid)

    def _force_foreground(self) -> None:
        if not self.is_visible():
            return
        try:
            hwnd = self._get_popup_hwnd()
            fg_hwnd = _user32.GetForegroundWindow()
            cur_tid = _kernel32.GetCurrentThreadId()
            fg_tid = (
                _user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
            )
            attached = False
            if fg_tid and fg_tid != cur_tid:
                attached = bool(_user32.AttachThreadInput(cur_tid, fg_tid, True))
            try:
                _user32.BringWindowToTop(wintypes.HWND(hwnd))
                _user32.SetForegroundWindow(wintypes.HWND(hwnd))
            finally:
                if attached:
                    _user32.AttachThreadInput(cur_tid, fg_tid, False)
        except Exception:
            pass

    @staticmethod
    def _is_any_mouse_button_down() -> bool:
        try:
            return bool(
                (_user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)
                or (_user32.GetAsyncKeyState(VK_RBUTTON) & 0x8000)
                or (_user32.GetAsyncKeyState(VK_MBUTTON) & 0x8000)
            )
        except Exception:
            return False

    def _start_outside_watcher(self) -> None:
        if not self.is_visible():
            return
        assert self.window is not None
        if self._watch_id:
            try:
                self.window.after_cancel(self._watch_id)
            except tk.TclError:
                pass
            self._watch_id = None
        self._prev_mouse_down = self._is_any_mouse_button_down()
        self._watch_id = self.window.after(40, self._watch_outside_click)

    def _watch_outside_click(self) -> None:
        self._watch_id = None
        if not self.is_visible():
            return
        assert self.window is not None

        try:
            if _user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000:
                self.close()
                return
        except Exception:
            pass

        mouse_down = self._is_any_mouse_button_down()
        if (
            mouse_down
            and not self._prev_mouse_down
            and (time.monotonic() - self._opened_at) >= 0.18
        ):
            pos = get_cursor_pos()
            if pos is not None:
                try:
                    wx = self.window.winfo_rootx()
                    wy = self.window.winfo_rooty()
                    ww = self.window.winfo_width()
                    wh = self.window.winfo_height()
                    inside = (wx <= pos[0] <= wx + ww) and (wy <= pos[1] <= wy + wh)
                except tk.TclError:
                    inside = False
                if not inside:
                    self.close()
                    return

        self._prev_mouse_down = mouse_down
        if self.is_visible():
            self._watch_id = self.window.after(40, self._watch_outside_click)

    def _reposition_and_focus(self) -> None:
        if self.window is None:
            return
        try:
            if not self.window.winfo_exists():
                return
        except tk.TclError:
            return
        self._visible = True

        self.window.update_idletasks()
        req_w = max(POPUP_WIDTH, self.window.winfo_reqwidth())
        req_h = self.window.winfo_reqheight()

        work_left, work_top, work_right, work_bottom = get_work_area()
        cursor = self._anchor_cursor or get_cursor_pos()

        if cursor and cursor[1] >= work_bottom - 160:
            target_x = cursor[0] - req_w // 2
        else:
            target_x = work_right - req_w - 12

        x = max(work_left + 8, min(target_x, work_right - req_w - 8))
        y = max(work_top + 8, work_bottom - req_h - 10)

        self.window.geometry(f"{req_w}x{req_h}+{x}+{y}")
        self._opened_at = time.monotonic()
        self.window.deiconify()
        self.window.update_idletasks()
        self.window.attributes("-alpha", 1.0)
        self.window.lift()
        self._force_foreground()
        self.window.focus_force()
        self._start_outside_watcher()


# ---------------------------------------------------------------------------
# Haupt-Controller (tkinter im Haupt-Thread + pystray run_detached)
# ---------------------------------------------------------------------------
class AgyTrayApp:
    """Verbindet pystray-Tray-Icon und tkinter-UI thread-sicher über eine Queue."""

    def __init__(
        self,
        smoke_test: bool = False,
        lang: str | None = None,
    ) -> None:
        self.smoke_test = smoke_test
        self.lang = set_language(lang)
        self.ui_queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._lock = threading.Lock()
        self._is_loading = False
        self._request_seq = 0
        self._running = True
        self._last_groups: list[dict[str, Any]] | None = None
        self._last_updated_at: datetime | None = None

        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(APP_TITLE)

        self.popup = UsagePopup(
            self.root,
            on_refresh_click=self.request_refresh,
            lang=self.lang,
        )
        self.popup._ensure_window()

        menu = pystray.Menu(
            pystray.MenuItem(
                _t("menu_show_refresh", self.lang),
                self._on_tray_show_refresh,
                default=True,
            ),
            pystray.MenuItem(_t("menu_quit", self.lang), self._on_tray_quit),
        )
        self.icon = pystray.Icon(
            "agy_usage_tray",
            icon=create_tray_icon_image(None),
            title=format_tooltip(None, None, lang=self.lang),
            menu=menu,
        )

    def run(self) -> None:
        """Startet pystray detached und führt die tkinter-Event-Loop im Haupt-Thread aus."""
        self.icon.run_detached()
        self.root.after(40, self._poll_ui_queue)
        if self.smoke_test:
            self.root.after(1500, self.quit)
        try:
            self.root.mainloop()
        finally:
            self._stop_icon()

    def _start_fetch_thread(self) -> None:
        """Startet genau eine Hintergrund-Abfrage, falls nicht bereits aktiv."""
        with self._lock:
            if self._is_loading:
                return
            self._is_loading = True
            self._request_seq += 1
            req_id = self._request_seq

        worker = threading.Thread(
            target=self._fetch_worker,
            args=(req_id,),
            daemon=True,
            name=f"agy-fetch-{req_id}",
        )
        worker.start()

    def request_refresh(
        self,
        anchor_cursor: tuple[int, int] | None = None,
        start_fetch: bool = True,
    ) -> None:
        """Öffnet das Popup sofort (mit Cache falls vorhanden) und startet ggf. Abfrage."""
        self.popup.show_loading(
            anchor_cursor=anchor_cursor,
            cached_groups=self._last_groups,
            cached_at=self._last_updated_at,
        )
        if start_fetch:
            self._start_fetch_thread()

    def quit(self) -> None:
        """Beendet Popup, Tray-Icon und tkinter-Hauptschleife sauber."""
        if not self._running:
            return
        self._running = False
        self.popup.destroy()
        self._stop_icon()
        try:
            self.root.quit()
            self.root.destroy()
        except tk.TclError:
            pass

    def _stop_icon(self) -> None:
        try:
            self.icon.visible = False
            self.icon.stop()
        except Exception:
            pass

    def _on_tray_show_refresh(self, _icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        cursor = get_cursor_pos()
        self._start_fetch_thread()
        self.ui_queue.put(("show_and_refresh", cursor))

    def _on_tray_quit(self, _icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        self.ui_queue.put(("quit", None))

    def _fetch_worker(self, req_id: int) -> None:
        try:
            payload = fetch_usage_data(lang=self.lang)
            groups = parse_usage_payload(payload, lang=self.lang)
            updated_at = datetime.now()
            self.ui_queue.put(("fetch_done", (req_id, groups, updated_at)))
        except Exception as exc:
            self.ui_queue.put(("fetch_error", (req_id, str(exc))))

    def _poll_ui_queue(self) -> None:
        """Verarbeitet UI-Nachrichten im Haupt-Thread (pollt niemals `agy`)."""
        if not self._running:
            return

        while True:
            try:
                event, data = self.ui_queue.get_nowait()
            except queue.Empty:
                break

            if event == "show_and_refresh":
                self.request_refresh(anchor_cursor=data, start_fetch=False)
            elif event == "quit":
                self.quit()
                return
            elif event == "fetch_done":
                req_id, groups, updated_at = data
                with self._lock:
                    is_current = req_id == self._request_seq
                    if is_current:
                        self._is_loading = False
                if is_current:
                    self._last_groups = groups
                    self._last_updated_at = updated_at
                    min_5h = compute_min_5h_percent(groups)
                    self.icon.title = format_tooltip(min_5h, updated_at, lang=self.lang)
                    self.popup.show_usage(groups, updated_at)
                    if min_5h is not None and min_5h < 20:
                        try:
                            self.icon.notify(
                                _t("notify_low_limit", self.lang, pct=min_5h),
                                title=APP_TITLE,
                            )
                        except Exception:
                            pass
            elif event == "fetch_error":
                req_id, error_msg = data
                with self._lock:
                    is_current = req_id == self._request_seq
                    if is_current:
                        self._is_loading = False
                if is_current:
                    self.popup.show_error(error_msg)

        if self._running:
            delay_ms = 25 if self._is_loading else 50
            self.root.after(delay_ms, self._poll_ui_queue)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="agy_tray.pyw",
        description="Windows 11 system tray app for `agy usage --json`.",
    )
    parser.add_argument(
        "--lang",
        choices=SUPPORTED_LANGS,
        type=str.lower,
        default=None,
        help="UI language ('en' or 'de'). Defaults to system language.",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Initialize tray and UI, then exit cleanly after 1.5s.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    parsed = _parse_args(argv)
    enable_dpi_awareness()
    app = AgyTrayApp(smoke_test=parsed.smoke_test, lang=parsed.lang)
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
