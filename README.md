# OmniControl – Erweiterung zum Architekturbuch
Das PDF bleibt die Grundlage. Diese Ergänzung implementiert eine erste lokale Version, keine abgenommene Anlage.

## Was bedeutet „Anlage läuft“?
Mit einem Tastendruck im Teufel-Profil startet **eine Sequenz**:
1. Der PC setzt am **Shelly Plug S Gen3** den Ausgang auf EIN und liest das Relais zurück. Erst bei `output:true` gilt **Steckdose an**.
2. Jetzt beginnt die pro Funktion einstellbare Wartezeit, damit die **DecoderStation 6** nach Netzwiederkehr bereit ist. Die drei Sekunden in der Demo sind ein Beispiel, kein Gerätewert.
3. Der ESP32 sendet einmal das IR-Einschaltsignal an die DecoderStation. Sein ACK nach TX-Ende bedeutet **IR gesendet**.
4. **Anlage läuft** bezeichnet den Betriebszustand nach erfolgreichem Einschalten der Anlage per IR. Das Makro ist nach Schritt 3 beendet; ohne Rückkanal kann es Schritt 4 nur erwarten, nicht beobachten. Profilfarbe = gewähltes Gerät, nicht Betriebsanzeige. Kein automatischer zweiter Versuch bei fehlendem ACK.

## System und Einstieg
Rii-USB → Linux/evdev → Profilrouter → entweder uinput für Linux oder Aktionen der Engine.
Engine → lokales WLAN/RPC für Steckdosen, USB/NDJSON für IR und RGB; kein Cloud-Dienst. PC bleibt die einzige Quelle der Konfiguration. GUI und Daemon schreiben nicht gleichzeitig. Kein unaufgeforderter Netz- oder IR-Befehl beim Start.

| Dateien | Aufgabe |
|---|---|
| `config.json`, `engine.py` | Profile, Steckdosen, Funktionen und wiederverwendbare Sequenzen/Parallelgruppen; atomar gespeichertes JSON ohne Datenbankdienst |
| `gui.py`, [Bedienung](docs/gui.md) | Lokaler Tk-Editor: Geräte, Funktionen, Farben, Tasten, Drag-and-drop, Simulation |
| `host.py`, `adapters.py`, [Host](docs/host.md) | CLI, IR-Lernen, Input-Daemon, Shelly und ESP-Transport |
| `inputs.py`, [Eingabe](docs/input.md) | Physische Schnittstellen, grab, virtuelle Eingaben und Wiederanbindung |
| `firmware/`, [Verdrahtung](docs/wiring.md) | PlatformIO, IR-Sender/Empfänger, dreikanalige PWM für analogen RGB-Strip |
| [Hardware, Preise und Geräteprüfung](docs/hardware.md) | Samsung UE43RU7440UXZG, DecoderStation 6 und Aktivsubwoofer, IR/ARC/CEC, Stückliste |
| `examples/simulation.json`, `tests/` | Ausschließlich synthetisches Einschaltbeispiel und Offline-Tests |

## Installation und erste Bedienung
Auf Debian-basiertem Linux: für den Editor Python 3 und python3-tk installieren; für Gerätebetrieb zusätzlich python3-evdev, python3-serial und python3-aiohttp. Aus diesem Ordner starten, nicht als root. Keine automatische Geräteerkennung oder Paketinstallation.
```sh
python3 -B -m unittest discover -s tests -v
python3 host.py --config examples/simulation.json test anlage_start --dry
test -e config.json || cp examples/start.json config.json
python3 gui.py
```
Tk-Interaktionstests benötigen ein Display; Windows: `py -3` statt `python3`. Simulation verwendet keine echte Zeit, IP oder serielle Schnittstelle. **Die Demo nie als Livekonfiguration verwenden**, auch nicht einzelne Funktionen daraus: ihr RAW-Signal ist erfunden.

Für die eigene Installation in der GUI die Steckdose „audio“ auf ihre geprüfte LAN-Adresse einstellen. Die Startkonfiguration enthält **keinen** vermeintlichen Teufel-Einschaltcode. Vor dem Anlegen des Startmakros:
- Lastfreigabe und Netz-/Standbyverhalten prüfen; Decoder und Endstufe unterscheiden. Mit manueller Bedienung die Zeit bis zur ersten zuverlässigen IR-Annahme mehrfach ermitteln, Reserve hinzufügen.
- Originalbefehl als eigene ID lernen ([Hostanleitung](docs/host.md)), separat am Gerät prüfen. Falls nur Toggle vorhanden: nicht als bedingungsloses EIN freigeben; insbesondere bei bereits laufender Anlage würde er sie ausschalten.
- GUI: IR-Funktion für den geprüften Code anlegen; Wartezeit einstellen. Sequenz **audio_netz_ein → wartezeit → eigene IR-Funktion** zusammenstellen, im Teufel-Profil auf eine nachgewiesene HID-Taste ziehen, simulieren, speichern. F1/F2/F3 im Startprofil sind beispielhafte Zuordnungen, keine gemessenen Fn-Ereignisse.
- Firmware-Ziel und Pinplan mit realer Hardware vergleichen. Erst danach Geräte einzeln in Betrieb nehmen. Weitere Steckdosen sind Konfigurationseinträge, keine weiteren Treiber; aktuell max. 256 je Katalog und vier gleichzeitig laufende Adapteraktionen. Abhängige Schritte gehören nie in dieselbe Parallelgruppe.
- Zur Abnahme: Profilwechsel und RGB bei ausgeschalteter Anlage, unterbrochene USB-/WLAN-Verbindung, bereits eingeschaltete Steckdose, doppelte Tastendrücke und Ziele von PDF S.16 separat prüfen. Originalfernbedienung als Rückfallebene behalten.

Nicht im geprüften Stand: Hardwareabnahme, protokollspezifische Toggle-Bits und IR-Haltewiederholung, Shelly-Authentifizierung, weitere physische RGB-Kanäle. Kein belegter diskreter Power-On-Code oder gemessener Kaltstartwert.

**Vor Livebetrieb:** Unbelegtes KEY_POWER wird im PC-Profil derzeit an Linux weitergereicht. Vor dem exklusiven Grab ausdrücklich belegen (z. B. leere Sequenz zum Unterdrücken). Die Profilfarbe wird erst bei expliziter Profilwahl gesetzt, nicht beim Start. Das Architektur-PDF, das Typenschild und die persönliche Laufzeitkonfiguration sind nicht Teil des Git-Repositories.
