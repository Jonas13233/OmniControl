# Host: simulieren, lernen, schalten

`host.py test FUNKTIONS_ID` ist **immer eine Simulation**, solange nicht ausdrücklich
`--live` am Unterbefehl steht. Es wird kein Port geöffnet, kein LAN-Gerät gesucht und
kein Eingang übernommen. Die Ausgabe ist die JSON-Liste von `DryAdapter.events`,
nicht der Zustand von Steckdose, TV oder Decoder.

Die CLI lädt standardmäßig die `config.json` neben `host.py` (dieselbe Datei wie
die [GUI](gui.md)). Eine andere Datei mit `--config PFAD` **vor** dem Unterbefehl
wählen. Die gesamte Datei muss den Vertrag in `engine.py` erfüllen. Eine neue
Konfiguration zunächst im Editor speichern. Ohne Hardware ausführbar:

```sh
python host.py --help
python host.py --config config.json test FUNKTIONS_ID --dry
python -B -m unittest discover -s tests -p test_adapters.py -v
```

### Bedienung nach getrennter Gerätefreigabe

| Syntax (Platzhalter ersetzen) | Wirkung |
|---|---|
| `host.py learn CODE_ID --serial PORT --live` | Erst nach der Meldung **„Empfänger bereit“** die Taste der Originalfernbedienung kurz drücken. Einen Frame in `codes` speichern. Kein IR-TX, kein Schalten. |
| `host.py test FUNKTIONS_ID --live [--serial PORT]` | Die Funktion mit einer neuen Engine **einmal wirklich** ausführen. Für IR, LED und Profilwechsel ist ein expliziter Port nötig. Ohne diese Aktionen ist keine Station nötig. |
| `host.py daemon --live [--serial PORT] EVENTPFAD [EVENTPFAD …]` | Eine Engine und einen Adapter an `inputs.listen(engine, paths)` übergeben. Nur die angegebenen Linux-Eingaben verwenden. Strg+C beendet den Dienst. |

`--live` ist eine Betriebsart, keine Geräte- oder Verdrahtungsfreigabe. **Nicht**
als Funktionstest des Installers ausführen. Vor dem Start reale Last, Adressen,
Board, Verdrahtung sowie Identität von Port und Eingaben unabhängig prüfen.
UART und Konfiguration nur durch jeweils einen Besitzer verwenden; keine parallelen
CLI-/Daemon-Instanzen. Der Daemon liest die Konfiguration beim Start, nicht laufend.
Er führt kein Einschaltmakro beim Start aus. Der Eingaberouter kann eine Tastatur
exklusiv übernehmen: Auswahl und Rechte siehe [Eingabe](input.md).

**Laufzeit:** Python 3 (mit `asyncio.to_thread`, ab 3.9).
Für Dry und die Hosttests genügt die Standardbibliothek. Erst der jeweilige
Livepfad benötigt [pyserial](https://pyserial.readthedocs.io/en/latest/pyserial_api.html)
für USB, [aiohttp](https://docs.aiohttp.org/en/stable/client_reference.html)
für das Shelly-RPC oder [python-evdev](https://python-evdev.readthedocs.io/)
für den Linux-Daemon. Keine automatische Installation, Portsuche oder
Schreibfreigabe. Einen stabilen, separat identifizierten USB-Pfad verwenden.

### Was eine erfolgreiche Aktion bestätigt

* **Steckdose:** An eine explizite RFC-1918-IPv4-Adresse im eigenen LAN, Port 80.
  `POST /rpc/Switch.Set` mit `{"id":0,"on":true}` bzw. `false`; `was_on` ist der
  *vorherige* Zustand. Anschließend genau ein `POST /rpc/Switch.GetStatus` mit
  `{"id":0}`. Erst ein passendes boolesches `output` für Kanal 0 lässt
  `plug()` mit `True` zurückkehren, auch beim Ausschalten. Die zwei Requests
  sind je Adresse serialisiert, je Request 3 s Gesamtzeit; keine Proxys,
  Redirects, Power-Retries oder Toggle-Kommandos. Bei HTTP 401/403 Abbruch:
  diese Implementierung unterstützt keine Shelly-Authentifizierung. Nicht zum
  Testen Schutz abschalten oder Kennwörter in die Konfiguration eintragen.
  Weitere Voraussetzungen: [Gen3-API, Lastgrenzen und Startpolitik](hardware.md).
* **IR / LED:** [Firmwarevertrag und Grenzen](wiring.md). 115200 8N1, ein
  NDJSON-Request pro LF, ein ausstehender Auftrag. Nach Öffnen 2 s Bootwartezeit
  (Öffnen kann den ESP32 zurücksetzen), dann `hello` mit passender numerischer
  ID und Version 1. Keine Aktion vor diesem Handshake. Die Antwort muss als
  vollständige, begrenzte Zeile mit der ID des Auftrags vorliegen. 0,5 s
  Schreibtimeout, 50 ms Lesetakt, 2 s Frist **pro Austausch**, nicht pro Byte.
  Keine Garantie für die Dauer von OS-Portöffnung oder Thread-Zuteilung.
  `send_raw` bestätigt das Ende der lokalen Übertragung, nicht, ob der TV
  den Frame gesehen hat. `led` bestätigt einen PWM-Sollwert, keine Lichtmessung.
* **Lernen:** Nach `learn_start` bis zu 30 s auf `capture` prüfen; nur
  `error/no_capture` wird erneut abgefragt. Speichern erst nach gültigem
  Frame **und** bestätigtem `learn_stop`. Bei unsicherem Stream keine weitere
  Schreiboperation zum Aufräumen; die Firmware begrenzt das Lernfenster auf
  60 s. 38 kHz sind angenommen, nicht gemessen. Keine automatische Wiedergabe.
  Bestehende ID nur mit `--replace` ersetzen. Die CLI liest die Konfiguration
  vor dem Speichern erneut und bricht bei erkennbarer Änderung ab; das ist
  keine Sperre gegen gleichzeitiges Speichern im Editor.

### Power- oder Streaming-Makro: wo abbrechen?

1. Erst den passenden Originalcode lernen, dann die IR-Funktion darauf verweisen
   lassen. Fehlende, leere oder ungültige Codes verhindern bereits das Laden der
   Konfiguration: **auch ein früherer Steckdosenschritt läuft nicht**. Die CLI prüft
   vor einer Livefunktion zudem erreichbare LAN-Ziele und die Angabe des Ports;
   beim Daemon prüft sie dies für alle belegten Funktionen. Keine dieser Prüfungen
   weist die Erreichbarkeit, den richtigen Gerätecode oder die Lastfreigabe nach.
2. Abhängige Schritte als **Sequenz**, nicht parallel, konfigurieren. Erst nach
   bestätigt eingeschaltetem Relais ggf. die am Verbraucher ermittelte Wartezeit
   verwenden. Falls nur ein Power-Toggle bekannt oder der Ausgangszustand
   unbekannt ist: kein automatisches Power-IR einplanen, Zustand manuell klären.
   Ein späteres bestätigtes Relais-`output` ist keine Gerätebereitschaft.
3. Fehlende Bestätigung, Zeitüberschreitung oder Abbruch während der Übertragung:
   der Auftrag **kann schon gewirkt haben**. Der Adapter sperrt weitere
   Hardwareaufträge; es gibt kein Replay, Reconnect mit Nachsenden oder
   automatisches Zurückschalten. Bereits begonnene parallele Aktionen sind
   nicht widerrufbar. Nach Fehlern Dienst beenden, Zustand vor Ort klären,
   erst danach bewusst neu starten. Ein neuer Prozess kennt den vorherigen
   Ausgang nicht.

Die Tests nutzen die echte Engine mit Transport-Doubles und temporären
Konfigurationen. Sie belegen Protokoll- und Fehlerpfade, **nicht** Reichweite,
Reaktionszeit, echte USB-Treiber, Relais- oder AV-Gerätezustände.
