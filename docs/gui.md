# OmniControl mit der Oberfläche einrichten

Im Projektordner mit Python 3 und Tkinter starten:

```sh
python gui.py
```

Die Oberfläche lädt die **`config.json` neben `gui.py`**, unabhängig vom aktuellen Arbeitsverzeichnis. Fehlt die Datei, beginnt sie mit dem Gerät `pc` und einer leeren Funktionsliste. Eine nicht lesbare oder von der Engine abgelehnte Datei wird beim Start nicht ersetzt. Die GUI verbindet sich weder mit Steckdosen noch mit einem IR-Sender oder HID-Empfänger.

## Beispiel: Steckdose auf eine Taste legen

1. **Verwaltung → Steckdosen → Neu …**: z. B. die ID `lampe` und die IPv4-Adresse der eigenen Steckdose eintragen. Das erfasst nur den Eintrag.
2. **Geräte → pc → Bearbeiten …**: eine Farbe über **Palette …** oder als `#rrggbb` wählen. Die Steckdose kann dem Gerät zugeordnet werden, muss es aber nicht. Diese Zuordnung ersetzt keine Schaltfunktion.
3. **Funktionen → Neu …**: ID `licht_ein`, Aktion **Steckdose schalten**, Ziel `lampe`, Zustand **Ein**.
4. **Belegungen & Makros → Fernbedienung**: Gerät `pc` auswählen. `licht_ein` aus der linken Liste auf die Zeile **KEY_POWER** ziehen. Alternativ Funktion und Tastenzeile auswählen und **Belegen** drücken. Eine neue Belegung ersetzt die vorherige **nur für dieses Gerät**. **Lösen** entfernt sie.
5. **Taste testen** drücken. Das startet die beim gewählten Gerät belegte Funktion, nicht die HID-Eingabekette. Das Protokoll zeigt die Ereignisse des `DryAdapter`, nicht den gemessenen Zustand eines Geräts. Erst **Speichern** (Strg+S) schreibt den Entwurf in die Datei.

Die vorgegebenen Linux-Tastennamen sind Belegungsplätze, kein Nachweis für die Signale einer bestimmten Fernbedienung. Für einen anderen bekannten HID-Tastennamen zuerst eine Funktion wählen, dann **Weitere Taste …** (z. B. `KEY_F1`).

## Makro zusammenstellen

Unter **Verwaltung → Funktionen → Neu …** eine Funktion vom Typ **Makro: nacheinander** oder **Makro: gleichzeitig** anlegen. Unter **Belegungen & Makros → Makro** das Zielmakro wählen:

- Funktionen aus der linken Liste auf einen Schritt ziehen, um sie davor einzufügen; unterhalb der Liste von Schritten ablegen oder **Anhängen** drücken, um sie am Ende einzufügen. Mehrfache Verwendung derselben Funktion ist möglich.
- Einen vorhandenen Schritt auf seine gewünschte Position ziehen oder mit **Hoch**/**Runter** verschieben. **Entfernen** löscht nur diesen Schritt, nicht die Funktion im Katalog.
- Für „Lampe ein, warten, Farbe wechseln“ zusätzlich Funktionen **Warten** (Millisekunden) und **LED-Farbe** anlegen. Die drei Funktionen in ein sequenzielles Makro ziehen. Eine parallele Gruppe ist ebenfalls eine Funktion und kann als Schritt verwendet werden. Direkte und indirekte Selbstaufrufe werden zurückgewiesen.
- Mit **Makro testen** den aktuellen Entwurf simulieren. Anschließend lässt sich das Makro wie jede andere Funktion auf eine Taste ziehen.

## Weitere Aktionen, Speichern und Grenzen

**Infrarot senden** verweist auf einen Eintrag unter **IR-Codes**. Dort Trägerfrequenz in Hz und die bekannte Folge von Puls-/Pausendauern in µs (Leerzeichen oder Kommas) eintragen. Der Editor lernt und sendet keine Signale. **Gerät wählen** verweist auf ein Geräteprofil. Das Farbfeld neben der Geräteauswahl zeigt die konfigurierte Profilfarbe, keine Rückmeldung einer echten LED.

Bestehende Einträge lassen sich doppelklicken oder über **Bearbeiten …** öffnen. IDs bleiben beim Bearbeiten stabil. Verwendete Funktionen, Steckdosen, IR-Codes und Zielprofile sind vor dem Löschen geschützt: zuerst die genannten Verweise umstellen oder entfernen. Beim Löschen eines Geräts entfallen dessen Tastenbelegungen; das Startgerät bleibt erhalten.

Ein Punkt im Fenstertitel kennzeichnet ungespeicherte Änderungen. Alle Tests laufen mit einem separaten Schnappschuss und frischem Simulationsadapter; es wird kein Hintergrunddienst gestartet oder umkonfiguriert. Bei einem Speicherfehler bleibt der Entwurf geöffnet. Beim Schließen fragt die Oberfläche, ob sie speichern, verwerfen oder abbrechen soll.

## Offline-Prüfung

Im Projektordner:

```sh
python -B -m unittest discover -s tests -p "test_gui.py" -v
```

Die Tests verwenden eigene Konfigurationen und temporäre Dateien. Die Tk-Tests benötigen eine grafische Sitzung (unter Linux alternativ ein bereits vorhandenes `xvfb-run`); ohne Display werden sie übersprungen. Geprüft werden u. a. Drag-and-drop per Tk-Mausereignissen, die modalen Eingabeformulare, Referenzschutz, Makroreihenfolge, Speichern/Laden und die Dry-Simulation. Die Tests verändern die Projektkonfiguration nicht.
