# Erweiterungsplan und Prüfstand
Basis: Architekturbuch Rev 1.0, S. 3–18. Keine Implementierung im Ausgangsordner. Foto und PDF unverändert lassen.
1. Architektur: ADR-01 bis -05 erhalten, lokale Steckdosen und profilgebundene Anzeigen ergänzen. Prüfung: Datenpfade und Fehlerfälle im README.
2. Geräte, Einkauf, Verdrahtung: Modelle, Schnittstellen, Dimensionierungsgrenzen, Quellen und offene Messungen dokumentieren.
3. Host: konfigurationsgetriebene Funktionen, Sequenzen und parallele Gruppen, Simulation, lokale Adapter. Prüfung: Offline-Tests ohne Hardware.
4. GUI: Geräte/Funktionen/Belegungen/Makros ohne Quellcode konfigurieren, lokale Tests und Drag-and-drop.
5. ESP32 und Linux-Eingabe: reale Adapter getrennt von Simulation; Abnahme mit genauem Board und HID-Liste ausstehend.
6. Installation und Inbetriebnahme: vom trockenen Test zu einzeln freigegebenen Hardwaretests; PDF-S.16 bleibt Maßstab.
7. Unabhängiger Abgleich mit Originalauftrag; offene Punkte ausdrücklich kennzeichnen.
Reihenfolge: erst Bestandsabgleich, dann Datenvertrag, Adapter und Oberfläche, anschließend Integrationstests. Keine Gerätezugriffe oder Installationen auf Zielsystemen.
