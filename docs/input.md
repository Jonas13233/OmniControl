# Fernbedienung unter Linux

Der **Host** ruft `await inputs.listen(engine, paths)` mit seiner bestehenden
`Engine(cfg, adapter)` auf. Die GUI ist ein Offline-Editor: Sie öffnet keine
Eingabegeräte und startet für den Realbetrieb keine zweite Engine.

## Auswahl und Rechte

- `paths` ist eine nichtleere Liste konkreter Remote-Eventpfade, **einer je
  HID-Schnittstelle** (z. B. Tastatur, Consumer Control und relative Maus).
  Am Ziel identifizierte Links unter `/dev/input/by-id/` oder
  `/dev/input/by-path/` verwenden. Keine Globs, Verzeichnisse, generischen
  `mice`-Knoten, Desktop-Tastaturen oder virtuellen Ausgänge angeben.
  Numerische `eventN` können nach Hotplug einem anderen Gerät gehören.
  Exakte Doppeleinträge werden entfernt; nicht zwei Aliase desselben Knotens angeben.
- Benötigt werden Linux mit evdev/uinput, Python mit `python-evdev`,
  Leserechte an den gewählten Eventknoten und Schreibrecht an `/dev/uinput`.
  Rechte eng per Geräte-/Dienstregel vergeben; keine globale Freigabe aller
  Eingaben. Eine unabhängige Tastatur zur Administration bereithalten.
- Pro Pfad ein eigener Reader mit exklusivem `grab()`. Für unterstützte
  Ereignisse entsteht je Schnittstelle ein eigener virtueller Ausgang
  (`OmniControl routed input`), kein zusammengeführtes Keyboard. Der Router
  sucht keine zusätzlichen Remote-Schnittstellen. Eigene virtuelle Ausgänge
  werden als Quelle abgewiesen.

## Routing

| Physisches Ereignis | Aktives Profil `pc` | Jedes andere Profil |
|---|---|---|
| Erstes Drücken einer belegten Taste | Host-Funktion, nicht zum Desktop | ebenso |
| Unbelegte Taste / Maustaste | virtuelles Down, später passendes Up | verwerfen |
| Relative Mausbewegung / Rad | Änderungen mit ursprünglicher Gruppierung bis `SYN_REPORT` | verwerfen |

`engine.cfg["bindings"][engine.profile]` bildet Linux-Namen wie `KEY_ENTER`
oder `BTN_LEFT` auf Funktions-IDs für `await engine.run(fid)` ab. Pro
numerischem Code nur einen evdev-Alias belegen. Globale Funktionen in allen
gewünschten Profilen belegen. Insbesondere **Power** explizit konfigurieren,
wenn die normale Linux-Power-Taste in `pc` nicht erwünscht ist.

**Keine Aktionswarteschlange:** Während ein per Eingabe gestarteter Lauf
aussteht, werden weitere belegte Presses verworfen (auch derselben
Ereignisgruppe); sie fallen nicht auf PC-Passthrough zurück. Eine bereits
anderweitig beschäftigte Engine entscheidet über die Ablehnung selbst.
Makros laufen als eigener asyncio-Task; der Mauspfad wartet nicht auf die
Aktion. Auch das potenziell wartende Erzeugen eines uinput-Geräts erfolgt
außerhalb des Eventloops. Engine und Adapter dürfen ihrerseits den Eventloop
nicht durch synchrone Wartezeiten blockieren. Keine Echtzeitgarantie.

**Repeat:** Down (`1`) startet höchstens einmal. Wiederholte Down-Meldungen
vor Up lösen nichts aus. Auto-Repeat (`2`) wird nur für tatsächlich virtuell
gedrückte PC-Tasten weitergegeben, nie als erneuter Funktionsaufruf. Up
(`0`) beendet den Tastenzustand; ein zweiter Druck nach Up ist ein neuer
Vorgang. Kein synthetischer Repeat-Timer, kein IR-Halten, Renew, Toggle oder
Abbruch bereits gestarteter Makros durch Loslassen/Abziehen. Das erfordert
einen eigenen Geräte- und Engine-Vertrag.

## Zustandsverlust und Grenzen

- Vor jedem Ereignis und im Leerlauf etwa alle 50 ms prüft der Router
  `engine.profile`. Bei erkanntem Wechsel lässt er **alle** von ihm virtuell
  gedrückten Tasten los und synchronisiert. Gehaltene physische Tasten
  bleiben bis Up gesperrt. Es gibt keinen Profilwechsel-Callback:
  kurzlebige Zwischenprofile zwischen zwei Prüfungen sind nicht beobachtbar.
- Bei `SYN_DROPPED` lässt der Router virtuelle Tasten los, ignoriert den
  beschädigten Rest bis einschließlich `SYN_REPORT` und holt den physischen
  Tastenzustand neu. Er synthetisiert daraus keine Presses oder Aktionen;
  verlorene Bewegung wird nicht rekonstruiert.
- Abgezogene/fehlende Pfade werden einzeln etwa jede Sekunde erneut geöffnet
  und gegriffen. Andere angeschlossene Pfade bleiben in Betrieb. Beim
  Abziehen oder geordneten Stop (Task-Cancellation) erfolgen virtuelle
  Releases + Sync, Schließen von uinput und Freigabe des Grabs durch Schließen
  des physischen Deskriptors. Bei fatalen Fehlern (z. B. fremder Grab oder
  fehlende Rechte) endet der Listener und räumt auch die anderen Pfade auf.
- Grabs sind **nicht atomar** über mehrere Interfaces. Vor der Übernahme,
  beim Wiederanschließen und nach Dienstende kann Linux die physischen
  Eingaben direkt sehen. Ein fehlender/vergessener Pfad ist nicht gefiltert.
  Bei Prozessabsturz schließt der Kernel die Deskriptoren; ein explizites
  Release durch den Prozess ist dann nicht garantiert.
- Unterstützt werden `EV_KEY` (inkl. Buttons), `EV_REL` und Frame-Sync.
  Keine ABS-/Multitouch-Übersetzung, Scan-Code-Weitergabe, LED-/Force-
  Feedback-Rückrichtung oder automatische HID-/VID/PID-Erkennung. Ein
  explizit gewähltes Interface ohne unterstützte Nutzereignisse wird
  gegriffen, aber nicht gespiegelt.

## Prüfung

`python -B -m unittest discover -s tests -p test_inputs.py -v` benutzt nur
Fake-Geräte und eine kontrollierbare Fake-Engine, kein `/dev/input` oder
`/dev/uinput`. Es ist kein Nachweis realer HID-Belegungen, udev-Rechte,
Desktop-Erkennung, Wiederholrate oder Latenz am Ziel.

Referenz: [python-evdev: Lesen, Grab und uinput](https://python-evdev.readthedocs.io/en/stable/tutorial.html);
[Linux Input Event Codes: EV_SYN, EV_KEY, EV_REL](https://docs.kernel.org/input/event-codes.html).
