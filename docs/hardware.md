# Hardware: Samsung-TV, Teufel-5.1-Anlage und lokale Steuerung

**Empfehlung:** TV und Decoder zunächst im normalen Standby betreiben. Lautstärke am Decoder mit gelerntem IR steuern, TV-Ton separat über HDMI-ARC erproben. Einen schaltbaren Netzanschluss nur für ein Gerät vorsehen, dessen Einschaltstrom, Verhalten nach Netzwiederkehr und Bereitschaftszeit geklärt sind. Eine eingeschaltete Steckdose ist weder ein eingeschalteter Fernseher noch ein hörbereiter Verstärker.

Öffentliche Produkt- und Preisrecherche, Stand **01.12.2026**. Kein Gerät kontaktiert, kein HDMI-, IR-, USB- oder RPC-Test ausgeführt. Beim Fernseher wird ausschließlich das Modell verwendet. Die nachfolgenden Prüfungen sind ein Plan für eine spätere, gesondert freigegebene Inbetriebnahme.

## 1. Was tatsächlich verbunden wird

| Von → nach | Verbindung und Zweck | Was sie nicht nachweist |
|---|---|---|
| Rii i25 → Linux-PC | 2,4-GHz-Funk an den mitgelieferten USB-Empfänger **am PC**: Tastatur und Air Mouse | Keine Garantie, dass Power, Medientasten oder Fn ein unterscheidbares Linux-Ereignis liefern |
| PC → ESP32 → Samsung oder DecoderStation | USB-Datenkabel, dann moduliertes IR mit Sichtverbindung; ESP32 empfängt beim Lernen das Signal der Originalfernbedienung | „Gesendet“ bestätigt nur den Sender, nicht die Ausführung am Ziel |
| Samsung ↔ DecoderStation 6 | HDMI vom **OUT/ARC des Decoders** zur **ARC-markierten Buchse des TV**. Bild einer Decoder-Quelle läuft zum TV, TV-Ton über ARC zurück. CEC übermittelt Steuerbefehle auf derselben Verbindung. | ARC ist kein Steuerprotokoll; funktionierender Ton beweist weder Lautstärkesteuerung noch gemeinsames Einschalten |
| DecoderStation → Aktiv-Sub → fünf Satelliten | Analoge Mehrkanalverbindung über Cinch zum Sub; Lautsprecherkabel vom Sub zu den Satelliten. Kanalnamen an beiden Enden zuordnen. | Der Sub ist hier die Endstufe für das Set, nicht nur ein separat schaltbarer Basskanal |
| PC → geschlossener Zwischenstecker → Verbraucher | Lokales WLAN/RPC für Netzspannung; je unabhängig geschaltetem Verbraucher ein eigener Kanal | Keine Bedienung von Eingang, Lautstärke oder Standby über den Netzschalter |

Der PC, sein USB-Host und der WLAN-Zugangspunkt gehören **nicht** hinter eine vom PC abzuschaltende Steckdose. Originalfernbedienungen aufbewahren. Beim Ausfall des PC bleiben die geprüften direkten IR-Tasten beziehungsweise die Originalbedienung verfügbar.

### Samsung UE43RU7440UXZG

[Samsung Service DE, exakter Modellcode und Downloads](https://www.samsung.com/de/support/model/UE43RU7440UXZG/) führt das Gerät unter UE43RU7440U und bietet das deutsche e-Manual an. [Modellhandbuch, S. 45](https://www.bedienungsanleitu.ng/samsung/ue43ru7440u/anleitung?p=45): **Einstellungen → Allgemein → Externe Geräteverwaltung → Anynet+ (HDMI-CEC)** aktivieren, kompatibles HDMI-Gerät anschließen und einschalten. Die automatische Verbindung kann *bis zu zwei Minuten* dauern. Das ist eine Angabe zur **CEC-Erkennung**, keine Startzeit des Fernsehers. Laut [S. 46](https://www.bedienungsanleitu.ng/samsung/ue43ru7440u/anleitung?p=46) muss das externe CEC-Gerät mindestens im Standby sein; nur ein Heimkinosystem wird angesteuert. [Samsung erklärt außerdem den Unterschied zur Universalfernbedienung](https://www.samsung.com/de/support/tv-audio-video/universalfernbedienung-nutzen/).

**Für dieses Setup:** ARC-markierten Anschluss statt einer vermuteten HDMI-Portnummer verwenden, externes Audiosystem als Tonausgabe wählen und zuerst eine interne TV-Quelle testen. Danach Tonformat und Kanalzuordnung mit einer bekannten Mehrkanalquelle prüfen: „Ton vorhanden“ ist kein 5.1-Nachweis. Power, Navigation und Quellenwahl einzeln auf IR-Empfang prüfen. Nicht jede Taste einer gekoppelten Smart Remote muss einen lernbaren IR-Puls senden. Kein bestimmter Samsung-IR-Code und kein selbsttätiger Start nach Stromausfall werden vorausgesetzt.

### Teufel DecoderStation 6 und US 2110/6 SW

Der [verlinkte Bericht vom 26.03.2015](https://bluray-disc.de/blu-ray-news/allgemein/80791-teufel_stellt_consono_35_complete_vor_51komplettsystem_mit_decoderstation_6) nennt für das **Consono 35 Complete** ausdrücklich DecoderStation 6, Aktiv-Subwoofer **US 2110/6 SW** und fünf Consono-35-Satelliten. Für den Decoder nennt er vier HDMI-Eingänge, einen HDMI-Ausgang mit ARC, CEC-Grundfunktionen, Dolby/Dolby Pro Logic II/DTS sowie Bluetooth 4.0 mit aptX. Decoder und Sub sind per Cinch verbunden; das historische Paket enthielt ein HDMI-Kabel und Lautsprecherkabel. **799,99 €** ist der damalige Setpreis; **300 W** ist die angegebene Audio-Gesamtausgangsleistung, weder Netzaufnahme noch Einschaltstrom.

[Teufels Verzeichnis älterer Produkte](https://support.teufel.de/api/v2/help_center/de/articles/360016770420.json) verweist für den Decoder auf den [produktspezifischen Support](https://teufel.de/decoderstation-6-104660000#pdp-support); die Shopseite war bei der Recherche durch eine Captcha-Seite verdeckt. Die konkrete Set-Zuordnung oben stützt sich auf den zeitgenössischen Bericht, nicht auf ein ausgelesenes Typenschild. „Consono 35“ ohne „Complete“ genügt nicht zur Identifikation des Subs. Insbesondere keine Schalterstellungen oder Trigger-Belegung eines US 2110/**1** SW übernehmen.

* **Decoder:** Lautstärke +/− und Stumm zunächst hier adressieren, nicht zusätzlich am TV. Direkte Eingangswahl ist einem zyklischen „Source“-Befehl vorzuziehen, aber erst nach Einzeltest freigeben. Getrennte IR-Codes für Ein und Aus sind nicht nachgewiesen. Bluetooth-Audio ist kein Ersatz für IR-Steuerung.
* **Sub:** Netz-/Betriebsartenschalter am vorhandenen Exemplar später mit der passenden Anleitung abgleichen. Ob er nach Netzwiederkehr spielt, im Standby bleibt oder erst auf Signal reagiert, ist offen. Einen eigenen IR-Empfänger, einen bestimmten Trigger-Eingang oder eine feste Auto-Standby-Frist nicht voraussetzen. Bei stummem System erst Sub-Bereitschaft, Lautstärke und gewählten Eingang unterscheiden.
* **CEC optional:** TV-Fernbedienung → TV → Decoder zunächst nur für einen Lautstärkeschritt prüfen, dann Quellenwechsel und Standby einzeln. Derselben physischen Taste nicht zugleich „Decoder-IR senden“ und „über CEC weiterleiten“ zuweisen. Ein HDMI-Ausgang am PC belegt keinen vom Host nutzbaren CEC-Adapter; dieser ist für TV↔Decoder nicht erforderlich.

### Rii Mini i25 Wireless, RT-MWK25 DE (nicht pauschal i25A)

[Rii Produktseite QWERTZ](https://www.riitek.eu/DE/Produkte/T-MWK25_DE.html) nennt deutsches Layout, 59 Tastaturtasten, gyroskopische Maus, USB-Funkempfänger, aufladbare Batterie und programmierbares IR. RF dient Maus/Tastatur, IR der direkten Fernbedienung. Die „bis zu“ 10 m RF bzw. 6 m IR sind Anbieterangaben. **Vor Einkauf:** Layout und Modellcode bestätigen lassen; die Fotos zeigen laut Anbieter das US-Layout.

Die Produktseite nennt einen Speicher/zehn IR-Tasten; der [Rii-Support, „Universelle Infrarot-Fernbedienung“](https://www.riitek.eu/DE/Unterstutzung/RT-MWK25_DE.html) beschreibt das Kopieren von Signalen zweier Sender. Daraus folgen **nicht** zwei vollständige Gerätespeicher oder zehn frei routbare USB-Tasten. Rii-Lernen (Original → Rii, danach direkte IR-Ausgabe) und Host-Lernen (Original → ESP32, danach PC-Profil) sind verschiedene Verfahren. Nur eines je Aktion nutzen. Später je Taste kurz/lang, Fn-Kombination, Maus an/aus, Loslassen und erster Druck nach Ruhezustand erfassen. Nur unterscheidbare HID-Ereignisse für den Profilrouter einplanen; andernfalls umbelegen oder als beschriftete direkte IR-Rückfallebene verwenden.

## 2. Netzschaltung: Shelly Plug S Gen3 und geschlossene Alternativen

[Shelly-Gerätedaten, Plug S MTR Gen3](https://kb.shelly.cloud/knowledge-base/shelly-plug-s-mtr-gen3): Modell **S3PL-00112EU**, geschlossener EU-Zwischenstecker, lokaler Standalone-Betrieb im WLAN, Verbrauchsmessung. Nennversorgung 220–230 V~, max. Schaltstrom **12 A**, max. **2500 W nur bei ohmscher Last**. TV-Schaltnetzteile und die Endstufe können kurze Einschaltstromspitzen haben. Den Stecker nicht allein wegen „300 W < 2500 W“ freigeben: Netztypenschild, Lastart sowie zulässige Schalt- und Einschaltbelastung abgleichen; bei fehlender Eignungsangabe im Standby belassen. Keine offene Netzrelaisplatine, kein Umbau eines Geräts, keine Netzspannung am ESP32.

[Gen3-Geräte-API](https://shelly-api-docs.shelly.cloud/gen2/Devices/Gen3/ShellyPlugSG3/) belegt genau **einen** Kanal `switch:0`. Der Pfad „gen2“ der Dokumentation gilt auch für dieses Gen3-Gerät. [Switch-Komponente: Set und GetStatus](https://shelly-api-docs.shelly.cloud/gen2/ComponentsAndServices/Switch/) und [lokales Webinterface, „Action on power on“](https://kb.shelly.cloud/knowledge-base/shelly-plug-s-gen3-web-interface-guide):

| Absicht | Lokaler Vertrag (Beispiele ohne Zieladresse, nicht ausgeführt) |
|---|---|
| Netz gezielt EIN / AUS | `POST /rpc/Switch.Set` mit JSON `{"id":0,"on":true}` bzw. `{"id":0,"on":false}`; Content-Type: application/json. **Kein Toggle.** |
| Schaltzustand prüfen | `POST /rpc/Switch.GetStatus` mit `{"id":0}`; boolesches Feld `output` prüfen. `was_on` aus der Set-Antwort beschreibt den **vorherigen** Zustand. |
| Nach Stromausfall | „Turn OFF“ als sichere Ausgangspolitik vorschlagen und zurücklesen. „Turn ON“ oder „Restore last known state“ nur bei bewusst gewünschtem Wiederanlauf. Das ist die Politik des **Relais**, nicht die des Fernsehers. |
| Zeitüberschreitung / Neustart | Keine erfolgreiche Wirkung behaupten: Zustand unbekannt, einmal frisch lesen, Makro bei weiterem Fehler abbrechen. Keine Power-Toggle-Folge nachholen. Zeitpläne, Auto-off und manuelle Betätigung können eine frühere Beobachtung überholen. |

Nur im eigenen LAN, ohne Portfreigabe; Cloud für diesen Ablauf nicht erforderlich. Authentifizierung und stabile lokale Namens-/Adresszuordnung bei Einrichtung vorsehen, Zugangsdaten nicht in Profile schreiben. Verbrauch ist höchstens ein zusätzliches Indiz nach Kalibrierung pro Verbraucher. Weder `output:true` noch Wattzahl bestätigen Bild, Eingang oder Ton.

| Geschlossener Kaufkandidat | Preisbeispiel AT | Entscheidung für dieses Projekt |
|---|---:|---|
| **Shelly Plug S Gen3**, weiß | [19,50 € AT][plug-at] / [19,50 € DE][plug-de] | Bevorzugt: dokumentierte lokale Sollwert- und Status-API; kein zusätzlicher Broker. Händler nennt ihn „Plus Plug S Gen3“; vor Bestellung auf **Gen3**, EU-Ausführung und Modell achten. |
| **Nous A1T** (nicht A1) | [16,90 € AT][nous-at] | Preiswertere lokale Alternative ab Werk mit Tasmota, Leistungsmessung und MQTT, ohne selbst zu flashen ([Hersteller](https://nous.technology/product/a1t.html)). Eigener Adapter für [Tasmota-Befehle](https://tasmota.github.io/docs/Commands/): explizit `Power ON/OFF`, Abfrage `Power`, Startpolitik `PowerOnState`; nicht Shelly-RPC. |
| **TP-Link Tapo P100** | [17,90 € AT][tapo-at] | Fertiger App-Schalter. [TP-Link DE](https://www.tp-link.com/de/home-networking/smart-plug/tapo-p100/) beschreibt Tapo-App, Zeitpläne und 10 A / 2300 W. Kein Nachweis auf dieser Produktseite für den hier benötigten offenen lokalen Set-/Status-Vertrag; **kein** Drop-in-Ersatz, nur bei akzeptierter App-Bedienung erwägen. |

Günstigste Alternative **ohne Netztrennung**: vorhandene Originalbedienung oder gelernte Rii-Tasten nutzen, soweit die Geräte im Standby reagieren. Eine geschlossene [One For All Contour 8 / URC 1280](https://www.oneforall.com/universal-remotes/urc-1280-contour-8) bietet laut Hersteller bis zu acht Geräte und eine Lernfunktion. Sie ersetzt allenfalls direkte AV-Bedienung, weder USB-Air-Mouse noch PC-Profile; Teufel-Codes vorher prüfen. Nicht in die Basissumme eingerechnet.

## 3. IR-Niederspannungsteil und Einkauf

Für den **klassischen** ESP32 sieht [die Stationsfirmware](../firmware/src/station.cpp) TX GPIO25, RX GPIO34 und RGB 26/27/33 vor; [Buildziel](../firmware/platformio.ini) ist `esp32dev`. Das ist ein Softwarevertrag, keine Identifikation des vorhandenen Boards. Vor Verdrahtung Boardvariante, USB-Datenport, Pinbeschriftung, 5-V-Entnahme und Strombudget prüfen. Nicht nach gleichem Pinnamen auf S3/C3 übertragen.

* **Sender:** +5 V → Vorwiderstand → Anode [Vishay TSAL6200, 940 nm](https://www.vishay.com/en/product/81010/) → Kathode an Drain [AO3400A](https://www.aosmd.com/products/mosfets/low-voltage-mosfets-12v-30v/ao3400a); Source an GND. GPIO25 über z. B. 100 Ω ans Gate, Gate mit 10 kΩ an GND: auch während Reset aus. Gemeinsame Kleinspannungsmasse; kein LED-Laststrom durch den GPIO. SOT-23 braucht passende Platine/Adapter. Für einen zweiten Abstrahlpunkt je LED **einen eigenen** Vorwiderstand verwenden und Gesamtstrom neu prüfen.
* **Strombegrenzung:** Beispiel für den ersten Nahversuch, **keine Messung**: bei 5 V, angenommenen 1,4 V LED-Flussspannung, vernachlässigtem MOSFET-Abfall und 220 Ω etwa 16 mA während „an“. Schlimmsten Fall mit maximaler Versorgung, minimalem Widerstand/Flussspannung, Datenblatt-Pulsdauer, Tastgrad, Wiederholung und möglichem Dauer-Ein nachrechnen. Die 47–68 Ω im Architekturbuch sind kein freigegebener Standardwert. Erst ausrichten, dann bei Bedarf innerhalb der geprüften Grenzen dimensionieren.
* **Empfänger:** [Vishay TSOP38238](https://www.vishay.com/en/product/82491/), an 3,3 V/GND, Abblockung nahe VS/GND, demodulierter aktiver Low-Ausgang an GPIO34. Pinreihenfolge aus dem Gehäusebild, nicht von ähnlich aussehenden Modulen übertragen. Das 38-kHz-Modul misst die Hüllkurve, **nicht** die Trägerfrequenz. Bei unbekanntem Protokoll mehrere saubere Kurz-/Langaufnahmen sichern, RAW-Zeiten und angenommene Trägerfrequenz getrennt führen. Wiederholrahmen/Toggle-Bit testen. Keine Wiederholung für Power; Lautstärke-Repeat nur bis Loslassen/Timeout.
* **Anzeige optional:** RGB-LED mit gemeinsamer Kathode an GND, pro Farbkanal ein eigener für Flussspannung und GPIO-Budget bemessener Vorwiderstand. Die Profilfarbe zeigt die PC-Auswahl, nicht den Zustand des Fernsehers. Sender mit Sicht auf beide Empfänger platzieren, Lerneingang gegen eigenes Streulicht abschirmen; kein undurchsichtiges Gehäuse vor der LED.

### Stückliste für einen Arbeitsplatz

**Preisarten:** „Shop“ = beim Abruf ausgewiesener Artikelpreis für die bezeichnete Variante, kein bestellter Warenkorb, keine Zusage von Lagerstand, Versand oder Endpreis nach Lieferland. „Budget“ = eigener Planansatz bzw. historische Konzeptzahl, kein Händlerangebot. Preise in Euro; Mengen für **einen** unabhängigen Steckdosenkanal und einen IR-Sender.

| Bestandteil | Menge | Einzelpreis / Art | Ansatz oder Quelle |
|---|---:|---:|---|
| Industrie-PC und ESP32 | je 1 | 0 zusätzlich, Bestand laut Konzept | Board, freie USB-Ports und PC-Netzteil bestätigen. Optionaler Ersatz-ESP32 [6,80 € AT](https://www.berrybase.at/esp32-nodemcu-development-board), nicht automatisch pinkompatibel. |
| Samsung, Teufel-Set, Originalbedienungen, HDMI/Cinch/Lautsprecherleitungen | 1 Satz | 0 zusätzlich unter Bestandsannahme | Fehlende Leitungen bedarfsgerecht nach Länge separat anbieten lassen; nicht mit historischem Setpreis rechnen. |
| Rii Mini i25 RT-MWK25 DE inkl. Dongle | 1 | 29,99, **Anbieter-Listenpreis** | [Deutschsprachige Riitek-EU-Produktseite](https://www.riitek.eu/DE/Produkte/T-MWK25_DE.html), kein nachgewiesener aktueller AT-/DE-Lagerbestand |
| TSOP38238 / TSAL6200 | je 1 | 0,80 / 0,27, Shop | [Empfänger AT][rx], [IR-LED AT][tx]; [IR-LED DE](https://www.berrybase.de/tsal6200-ir-sendediode-5mm-170-940nm-60mw-sr-2-pin-durchsteckmontage) ebenfalls 0,27 |
| 100 nF / Lochraster 5 × 7 cm | je 1 | 0,05 / 0,30, Shop | [Kondensator AT][cap], [Platine AT][pcb] |
| RGB-Anzeige, gemeinsame Kathode | 1 | 1,90, Shop | [RGB-LED AT](https://www.berrybase.at/rgb-led-gemeinsame-kathode-5mm); nur bei Profilanzeige bestücken |
| AO3400A mit Träger, LED-/Gate-/RGB-Widerstände, Draht, Steckverbinder | 1 Satz | 3–8, Budget | Reserve für Einzelmengen und SMD-Adapter; nicht im LED-Preis enthalten |
| USB-Datenkabel, Kleinspannungsgehäuse, Befestigung | 1 Satz | 5–20, Budget | Passform, IR-Fenster und vorhandene Kabel entscheiden. Optionaler realer Gehäuse-Preisanker: [16,65 € DE](https://www.berrybase.de/abs-kunststoffgehaeuse), keine Passformfreigabe. |
| Passendes Industrie-PC-Netzteil, falls fehlend | 0 oder 1 | 15, Budget aus Architekturbuch S. 15 | Spannung, Leistung, Polarität und Stecker zuerst bestimmen; kein universelles Kaufangebot |
| Shelly Plug S Gen3 EU | 1 je unabhängigem Verbraucher | 19,50, Shop | [AT][plug-at] / [DE][plug-de]; Alternativen ersetzen diese Position, sie kommen nicht hinzu |

**Rechnung:** Die vier AT-Artikel für IR-Empfang, IR-Sendung, Abblockung und Platine ergeben **1,42 €**. Mit Profil-LED **3,32 €**, mit einer Shelly **22,82 €** an ausgewiesenen Shoppreisen. Mit Rii-Listenpreis und den zwei Materialbudgets ergibt sich ein **gemischter Planwert von 60,81–80,81 €**, bei fehlendem PC-Netzteil **75,81–95,81 €**, jeweils ohne Versand und ohne fehlende AV-Kabel. Bereits vorhandene Rii: 29,99 € abziehen. Zweiter unabhängiger Steckkanal: 19,50 € zusätzlich; drei solche Steckdosen allein wären 58,50 €, **keine** Empfehlung, alle drei Geräte hart zu schalten. Der frühere Konzeptansatz von 57–63 € ist kein heutiger Komplettpreis und enthielt die Steckdosenoption nicht.

## 4. Inbetriebnahme: vom unbekannten Zustand zur freigegebenen Aktion

1. **Ohne Zielgerät beginnen.** Im Simulator Netzwiederkehr, RPC-Timeout, veralteten Status, IR-Toggle bei unbekanntem Zustand und Abbruch während der Wartezeit durchspielen. Erwartung: kein spontanes Einschalten nach Dienststart, keine blind wiederholte Aktion, Zustand bleibt bei fehlendem Beleg „unbekannt“. Klären, welcher manuelle Weg im Fehlerfall verfügbar ist.
2. **Später, erst nach Freigabe: Eingabe und IR getrennt.** Rii-Ereignisliste pro Taste anlegen. Am ESP32 zuerst Reset ohne Sendepuls, dann eine harmlose Funktion je Originalfernbedienung lernen und am richtigen Ziel mit Sichtverbindung testen. Kurzer Tastendruck = ein Schritt; langes Halten = begrenzte Wiederholung, keine Doppelbedienung über CEC. Erst danach Power erfassen.
3. **AV-Kette ohne Netzschaltung prüfen.** Bei geringer Lautstärke Decoder, Sub und TV manuell in bekannten Zustand bringen. Interne TV-Quelle → ARC → Decoder → korrekte Kanäle prüfen; externen Zuspieler separat testen. Beobachten, ob Anynet+ beim Einschalten bereits den Decoder weckt oder die Quelle wechselt. Erst dann je Funktion genau einen Steuerweg wählen.
4. **Steckdose separat zuordnen.** Nur an einem ausdrücklich ausgewählten Verbraucher, zunächst ohne Einschaltmakro: lokalen Kanal, Relais-Startpolitik und Statusabfrage prüfen. Keine parallelen Änderungen per App/Zeitplan. Stromunterbrechung nur bei zulässigem Gerätezustand; insbesondere nie bei Firmwareupdate, Aufnahme oder Schreibvorgang. Netztrennung nicht als normalen Power-Off-Ersatz konfigurieren.
5. **Kaltstart und Standby-Wakeup separat vermessen.** Pro Gerät vorherigen Gerätezustand, Schalterstellung und CEC-Konfiguration notieren. Ab bestätigtem `output:true` Zeit bis Standby-Anzeige, bis zum ersten zuverlässig angenommenen ungefährlichen Befehl und bis Bild/korrektem Ton getrennt erfassen. Beim Sub auch „Signal liegt an“ gegenüber „nur Netz vorhanden“ testen. Nie mehrere Power-Toggles als Bereitschaftsprobe schicken. Mehrere Wiederholungen mit störungsarmen Abständen; Minimum/Maximum und Ausreißer dokumentieren. Ohne belegte Bereitschaft **keinen** universellen Boot-Delay vorgeben.
6. **Erst jetzt Sequenz parametrisieren.** Netz EIN → Status bestätigt → gerätespezifische Wartezeit (schlechtester beobachteter Wert plus dokumentierte Reserve) → falls noch nötig bestätigter diskreter Wake-Befehl → Eingang → Audio. Bei reinem Toggle und unklarem Startzustand manuelle Bestätigung statt Umschalten. Falls CEC das Gerät schon geweckt hat: kein zweites Power-IR. Deadline bei fehlendem Bild/Ton: stoppen, Ziel prüfen, nicht den Strom zyklisch unterbrechen. Ausschalten: geordnet in Standby, herstellergerechte Nachlaufzeit respektieren; nur ausdrücklich freigegebene Last anschließend vom Netz trennen.

| Abnahmeprotokoll (noch ohne Messwerte) | Jeweils zu protokollieren |
|---|---|
| Samsung: Standby → Bild / Netz zurück → erster IR-Befehl | Ausgangszustand, erstmals akzeptierter Befehl, Zeit bis Bild, CEC-Nebenwirkung |
| Decoder: Standby / Netz zurück → gewählte Quelle | Display, Quelle, Lautstärke, erster zuverlässiger Lautstärkeschritt; getrennte On/Off-Codes oder nur Toggle? |
| US 2110/6 SW: Netz zurück ohne / mit Audiosignal | Betriebsart, Bereitschaftsanzeige, Zeit bis Ton auf richtigem Kanal, unbeabsichtigtes Knacken |
| Shelly: Relaisstatus vs. Gerätezustand | Soll, `was_on`, frisches `output`, physische Beobachtung; Verhalten bei WLAN-Ausfall und manueller Bedienung |
| Ende-zu-Ende nach Architekturbuch S. 16 | Zielwerte, keine Istwerte: zusätzlicher Mausweg <10 ms, IR-Sendebeginn <50 ms, bei 5 m ≥99 % Erfolg mit Stichprobe und Winkel, keine doppelten/hängenden Eingaben, USB-Reconnect ≤5 s, ≥24 h Dauerlauf; Offlinebetrieb ohne Internet, bei RPC mit lokalem WLAN |

Freigabe pro **Funktion und Gerätepaar**, nicht pauschal pro Produkt. Wenn beispielsweise ARC-Ton funktioniert, CEC-Power aber unzuverlässig bleibt, bleibt ARC nutzbar und nur das Power-Makro gesperrt.

[plug-at]: https://www.berrybase.at/shelly-plus-plug-s-gen3-bluetooth-wlan-steckdose-mit-messfunktion-und-rgb-led-matter-weiss
[plug-de]: https://www.berrybase.de/shelly-plus-plug-s-gen3-bluetooth-wlan-steckdose-mit-messfunktion-und-rgb-led-matter-weiss
[nous-at]: https://www.berrybase.at/nous-a1t-smarte-steckdose-tasmota-firmware-wlan
[tapo-at]: https://www.berrybase.at/tp-link-tapo-p100-mini-smart-wlan-steckdose
[rx]: https://www.berrybase.at/ir-infrarot-remote-receiver-empfaenger-tsop38238
[tx]: https://www.berrybase.at/tsal6200-ir-sendediode-5mm-170-940nm-60mw-sr-2-pin-durchsteckmontage
[cap]: https://www.berrybase.at/keramikkondensator-100nf-50v-10-tht-2-54mm
[pcb]: https://www.berrybase.at/lochrasterplatine-5x7cm-mit-einseitiger-kupferauflage
