<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Sprache-English-21262d?style=flat-square&labelColor=161b22" alt="English" height="24"></a>&nbsp;<a href="README.de.md"><img src="https://img.shields.io/badge/Deutsch-1f6feb?style=flat-square&labelColor=161b22" alt="Deutsch" height="24"></a>
</p>

<div align="center">

<img src="./assets/banner.svg" alt="agy-usage-tray — Windows-11-System-Tray-Popup für Google Antigravity CLI Nutzungslimits" width="100%">

<p>
  <img src="./assets/badge-python.svg" alt="Python 3" width="88" height="26">&nbsp;&nbsp;<img src="./assets/badge-windows.svg" alt="Windows 11" width="104" height="26">&nbsp;&nbsp;<img src="./assets/badge-agy.svg" alt="Antigravity CLI" width="122" height="26">&nbsp;&nbsp;<a href="LICENSE"><img src="./assets/badge-license.svg" alt="MIT-Lizenz" width="107" height="26"></a>
</p>

<p>
  <sub><a href="#schnellstart">Schnellstart</a> · <a href="#funktionsweise">Funktionsweise</a> · <a href="#autostart-unter-windows">Autostart</a> · <a href="#fehlerbehebung">Fehlerbehebung</a> · <a href="#dateien">Dateien</a></sub>
</p>

</div>

**Behalte deine 5-Stunden- und Wochenlimits der Google Antigravity CLI (`agy`) direkt über die Windows-11-Taskleiste im Blick – auf Abruf, ohne Konsolenfenster und ohne Hintergrund-Polling.**

<table>
  <tr>
    <td width="33%" valign="top">
      <h3>📊 Tray-Popup auf Abruf</h3>
      Ein Linksklick auf das Tray-Icon öffnet ein kompaktes, rahmenloses <b>Windows-11-Dark-Mode-Popup</b>
      mit abgerundeten Ecken, farbcodierten Pill-Fortschrittsbalken, Modellgruppen-Tooltips
      (<code>ⓘ</code>) und lokalen Reset-Countdowns.<br><br>
      <a href="#funktionsweise">→ Funktionsweise</a>
    </td>
    <td width="33%" valign="top">
      <h3>⚡ Kein Hintergrund-Polling</h3>
      Führt <code>agy usage --json</code> lautlos (ohne Konsolenfenster) <b>nur auf ausdrücklichen Wunsch</b> aus
      – per Klick aufs Tray-Icon, Menüpunkt oder die <code>↻</code>-Schaltfläche. Zwischengespeicherte Werte erscheinen
      sofort, während frische Daten im Hintergrund geladen werden.<br><br>
      <a href="#schnellstart">→ Schnellstart</a>
    </td>
    <td width="33%" valign="top">
      <h3>🔔 Tooltip &amp; Warnhinweise</h3>
      Fahre mit der Maus über das Taskleisten-Icon, um den <b>niedrigsten aktiven 5-Stunden-Wert</b> und den
      Zeitpunkt der letzten Aktualisierung zu sehen. Löst automatisch eine Windows-Benachrichtigung aus, sobald ein
      aktives 5-Stunden-Limit unter 20&nbsp;% fällt.<br><br>
      <a href="#statusfarben">→ Statusfarben</a>
    </td>
  </tr>
</table>

*Die Benutzeroberfläche (Popup, Tray-Menü, Tooltips und Fehlermeldungen) unterstützt automatisch **Deutsch und Englisch** anhand deiner Windows-Systemsprache und lässt sich jederzeit per `--lang de` oder `--lang en` umschalten.*

<p align="center">
  <img src="./assets/screenshot-popup-de.png" alt="agy-usage-tray Dark-Mode-Popup unter Windows 11 (Deutsch)" width="380">
  <br>
  <sub>Live-Windows-11-Dark-Mode-Popup mit 5-Stunden- und Wochenlimits sowie lokalen Reset-Countdowns.</sub>
</p>

## Inhalt

- [Schnellstart](#schnellstart)
- [Funktionsweise](#funktionsweise)
- [Statusfarben](#statusfarben)
- [Autostart unter Windows](#autostart-unter-windows)
- [Fehlerbehebung](#fehlerbehebung)
- [Dateien](#dateien)
- [Über](#über)
- [Lizenz](#lizenz)

## Schnellstart

Erfordert **Windows 10/11**, **Python 3.10+** und eine installierte **Google Antigravity CLI (`agy`)** (entweder im `PATH` oder unter `%LOCALAPPDATA%\agy\bin\agy.exe`).

```powershell
git clone https://github.com/Kinimod9/agy-usage-tray.git
cd agy-usage-tray

python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt

# Lautlos starten (ohne Konsolenfenster)
.\.venv\Scripts\pythonw.exe .\agy_tray.pyw
```

Nach dem Start erscheint das Antigravity-Symbol im Windows-Infobereich (System Tray):
- **Linksklick** auf das Tray-Icon (oder *Limits anzeigen / aktualisieren* im Rechtsklick-Menü) öffnet das Popup und fragt die aktuellen Limits ab.
- Ein Klick auf **`↻`** im Popup-Header startet jederzeit eine neue Abfrage.
- Ein Klick außerhalb des Popups oder die **`Esc`**-Taste schließt das Fenster wieder.
- Rechtsklick auf das Tray-Icon → **`Beenden`** schließt die Anwendung.

Um die automatische Spracherkennung zu überschreiben, übergib `--lang de` oder `--lang en`:

```powershell
.\.venv\Scripts\pythonw.exe .\agy_tray.pyw --lang de
.\.venv\Scripts\pythonw.exe .\agy_tray.pyw --lang en
```

Zum schnellen Prüfen der Tray- und Tkinter-Initialisierung ohne dauerhaften Betrieb steht `--smoke-test` zur Verfügung (beendet sich nach 1,5&nbsp;s sauber selbst):

```powershell
.\.venv\Scripts\python.exe .\agy_tray.pyw --smoke-test
```

## Funktionsweise

```mermaid
flowchart LR
    T["Tray-Icon<br>(pystray-Thread)"] -->|Queue-Event| UI["Tkinter-Main-Loop<br>(UsagePopup)"]
    UI -->|zeigt Cache sofort| P["Rahmenloses Dark-Popup<br>(DWM abgerundete Ecken)"]
    T -->|startet Worker| W["Hintergrund-Thread<br>agy usage --json"]
    W -->|geparste Gruppen| UI
    UI -->|aktualisiert| TT["Tray-Tooltip &<br>Low-Limit-Hinweis"]
```

- **Thread-sichere Architektur:** `pystray` läuft im Hintergrund (`run_detached`), während `tkinter` den Haupt-Thread besitzt; alle UI-Updates laufen über eine thread-sichere `queue.Queue`.
- **Nur eine aktive Abfrage gleichzeitig:** Mehrfache Klicks während einer laufenden Abfrage starten keine doppelten `agy`-Prozesse; ausschließlich die aktuellste Anfrage aktualisiert die Anzeige.
- **Natives Windows-11-Verhalten:** Aktiviert DPI-Awareness (`SetProcessDpiAwareness`), nutzt abgerundete Windows-11-Ecken (`DwmSetWindowAttribute` / `DWMWCP_ROUND`), positioniert das Popup sauber über der Taskleiste nahe dem Cursor und schließt es bei Außenklicks oder `Esc`.
- **Icon-Fallback-Kette:** Verwendet zuerst das mitgelieferte `agy_icon.png`, greift bei Bedarf auf das lokale Icon der Antigravity-Desktop-App zurück (`%LOCALAPPDATA%\Programs\antigravity\resources\app.asar.unpacked\icon.ico`) und rendert andernfalls ein schlichtes „A“-Symbol.

## Statusfarben

| Verbleibendes Kontingent | Balken &amp; Text im Popup | Bedeutung |
| :---: | :---: | :--- |
| **50 % – 100 %** | `#60A5FA` (Blau) | Ausreichend Kontingent verfügbar |
| **20 % – 49 %** | `#F59E0B` (Bernstein) | Mittleres verbleibendes Kontingent |
| **0 % – 19 %** | `#EF4444` (Rot) | Niedriges Kontingent (löst beim Aktualisieren eine Windows-Benachrichtigung aus) |
| **Deaktiviert / Erschöpft** | `#4B505A` (Gedämpftes Grau) | Bucket deaktiviert (z. B. Wochenlimit erschöpft) |

## Autostart unter Windows

Um `agy-usage-tray` automatisch beim Windows-Login zu starten:

1. `Win + R` drücken, `shell:startup` eingeben und mit Enter bestätigen.
2. Eine Verknüpfung zur `pythonw.exe` deiner virtuellen Umgebung anlegen und `agy_tray.pyw` als Argument übergeben:
   - **Ziel:** `"C:\Pfad\zu\agy-usage-tray\.venv\Scripts\pythonw.exe" "C:\Pfad\zu\agy-usage-tray\agy_tray.pyw"`
   - **Ausführen in:** `C:\Pfad\zu\agy-usage-tray`

## Fehlerbehebung

| Symptom | Ursache &amp; Lösung |
| :--- | :--- |
| Popup meldet `Die ausführbare Datei 'agy' wurde nicht im PATH ... gefunden.` | Prüfe, ob `agy` installiert und im `PATH` oder unter `%LOCALAPPDATA%\agy\bin\agy.exe` erreichbar ist. |
| Popup zeigt `` `agy usage --json` fehlgeschlagen `` | Führe `agy usage --json` einmal im Terminal aus, um zu prüfen, ob du angemeldet bist und gültiges JSON zurückkommt. |
| Tray-Icon versteckt sich im Überlaufmenü (`^`) | Ziehe das Symbol aus dem Überlaufmenü direkt auf die Taskleiste oder aktiviere es unter *Einstellungen → Personalisierung → Taskleiste → Andere Taskleistensymbole*. |
| App beendet sich beim Start mit `pythonw.exe` sofort wieder | Starte `.\.venv\Scripts\python.exe .\agy_tray.pyw` in PowerShell, um den Python-Traceback zu sehen (meist fehlt `pystray` oder `Pillow` in der aktiven Umgebung). |

## Dateien

| Datei | Zweck |
| :--- | :--- |
| [`agy_tray.pyw`](agy_tray.pyw) | Komplette System-Tray-App, `agy usage --json`-Aufruf/-Parser und rahmenloses Windows-11-Dark-Mode-Popup |
| [`agy_icon.png`](agy_icon.png) | Icon für Tray und Popup-Header |
| [`requirements.txt`](requirements.txt) | Python-Abhängigkeiten (`pystray`, `Pillow`) |
| [`assets/`](assets/) | Dark-Mode-SVG-Banner, Badges und Popup-Screenshots für die READMEs |

## Über

Entwickelt von [Kinimod9](https://github.com/Kinimod9) mit Unterstützung von **Gemini Code Assist** (Google / Antigravity). Keine Verbindung zu Google; Produktnamen dienen ausschließlich der Beschreibung der Kompatibilität.

## Lizenz

MIT – siehe [LICENSE](LICENSE).
