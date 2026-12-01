# IR-Station und analoge RGB-Profilanzeige

**Referenz, keine Anschlussfreigabe:** klassischer ESP32-WROOM-32 auf einem ESP32-DevKitC-artigen Board mit USB-UART. `firmware/platformio.ini` baut für `esp32dev`; das identifiziert **nicht** das vorhandene Board. Erst Aufdruck, Boardrevision, Schaltplan, zugängliche IOs, Lasten und Versorgung abgleichen. Nicht die Position eines Pins vom Foto abzählen. Kein Erstversuch mit ESP32-C3/S2/S3, unbekanntem Empfängermodul, 12-V-Strip oder adressierbarer LED nach diesem Pinplan.

| Netz (IO-Nummer, nicht Steckplatz) | Verbindung | Funktion / Ruhezustand |
|---|---|---|
| GPIO25 | Gate-Widerstand → IR-MOSFET | RMT-TX, Mark = modulierter High-Pegel; AUS = Low |
| GPIO34 | OUT des TSOP38238 | RMT-RX, Eingang **ohne internen Pull-up**, Mark = Low |
| GPIO26 / 27 / 33 | Rot / Grün / Blau, je ein Kanal | LEDC-PWM, 5 kHz, 8 Bit, aktiv High; Boot = 0/0/0 |
| 3V3, GND | TSOP-Versorgung, LED-Bezug | GPIO ausschließlich 3,3-V-Logik |
| USB am DevKit | USB-UART zum PC | UART0, 115200 8N1; IO1/3 nicht für Lasten nutzen |

Flash-, Strapping- und UART0-Pins bleiben frei. Verdrahten nur spannungsfrei. Alle **Niederspannungs**-Lastkreise mit definierter gemeinsamer Masse, Laststrom nicht durch den GPIO/RX-Massepfad führen. Kein Netzspannungsaufbau. Kein externes 5 V auf einen bereits per USB gespeisten Board-5V-Pin; Lastversorgung separat oder nur einen laut Board-Schaltplan zulässigen Versorgungspfad verwenden. Externe Lastspannung nie auf einen GPIO/3V3-Pin.

## IR-Sender (Architekturbuch S. 9)

    +5 V (geregelt) ── R_IR ── Anode 940-nm-LED Kathode ── D  AO3400A
                                                          S ── GND
    GPIO25 ── 100 Ω ── G
                       └── 10 kΩ ── S

Gate-Source-Pulldown **am Transistor**: auch bei Reset, hochohmigem ESP32 oder abgezogenem USB AUS. Source an GND, nicht als High-Side-Sourcefolger betreiben. AO3400A ist ein Beispiel mit spezifiziertem Einschaltwiderstand schon bei 2,5 V Gate-Spannung; die Schwellspannung allein ist kein Auswahlkriterium. Gehäuse-Pinout und S/D/G prüfen. Je parallelem LED-Zweig ein eigener Widerstand. Nicht in die unsichtbare IR-Quelle blicken.

**Konservative Erstbestückung als Rechenbeispiel, keine Reichweitenzusage:** TSAL6200, 330 Ω ±5 %, 0,25 W; für eine belastbar auf höchstens 5,25 V begrenzte Quelle. Allgemein
`I_max = (U_B,max − U_F,min − U_DS,min) / R_min`. Selbst mit beiden Durchlassspannungen als 0 V: höchstens 5,25 V / (330 Ω × 0,95) ≈ **16,8 mA**, Widerstand höchstens **88 mW** auch bei Dauer-EIN. Im Datenblatt Dauerstrom, Leistung und Temperatur-Derating der konkreten Diode prüfen; Treiber, Leiterbahn und Versorgung müssen den Fehlerfall ebenfalls tragen. PDF-Beispiele mit 47–68 Ω **nicht** ungeprüft übernehmen: 33 % Träger-Tastgrad begrenzt nicht den Spitzenstrom und ersetzt keine Puls-/Temperaturrechnung.

## IR-Empfänger

TSOP38238 **in der im Datenblatt gezeigten Ansicht**: Pin 1 OUT → GPIO34, Pin 2 GND, Pin 3 VS → 3V3. 100 nF keramisch direkt zwischen VS und GND; bei Störungen Versorgungsfilter nach Vishay-Anwendungsschaltung auslegen. OUT des Referenztyps ist intern hochgezogen; bei anderem Ausgangstyp ggf. einen externen Pull-up **nur nach 3V3** dimensionieren. VS1838B, Breakouts mit Vorwiderständen, Pull-ups oder anderer Pinreihenfolge nicht gleichsetzen. Direkte Einstrahlung des Senders in den Empfänger und lange parallele Last-/Signalleitungen vermeiden.

## RGB-Anzeige: zwei unterschiedliche Lastfälle

* **Referenz: kleine vierbeinige RGB-LED, gemeinsame Kathode.** Kathode an GND. Jeder GPIO über **seinen eigenen** 1 kΩ ±5 % (z. B. 0,125 W) an die betreffende Anode; je GPIO zusätzlich 10 kΩ nach GND für AUS vor Firmwarestart. Unabhängig von der Farbe gilt bei angenommenen maximal 3,6 V: LED-Strom < 3,8 mA je Kanal (< 11,4 mA bei Weiß), plus ≤ 0,36 mA/Pulldown nominal. Widerstandsleistung < 14 mW je Farbzweig. Tatsächliche Helligkeit hängt von Durchlassspannung und Wirkungsgrad ab; Blau kann an 3,3 V dunkel sein. Beide Werte, Polarität, Pinreihenfolge, Strom des gemeinsamen Anschlusses und Board-Strombudget vorab verifizieren. Kein gemeinsamer Vorwiderstand.
* **Alternative: analoger Konstantspannungs-RGB-Streifen mit gemeinsamem Plus und eingebauter Strombegrenzung.** Niemals vom GPIO oder USB-Board speisen. Passendes externes SELV-Netzteil an Streifen-Plus; je Farbminus an Drain eines eigenen 3,3-V-tauglichen Low-Side-N-MOSFET, Sources an Last-GND, gemeinsame Signalmasse, je Gate 100 Ω in Serie und 10 kΩ nach Source. Logik bleibt aktiv High. **Ohne Typ, Länge, W/m, Nennspannung und Kühlung keine Freigabe.** Alle drei Farben gleichzeitig rechnen: z. B. nur falls Typenschild 12 V / 14,4 W pro Meter ausweist, für 1 m rechnerisch 1,2 A bei Weiß; Netzteil mit Reserve (z. B. ≥ 1,5 A), Sicherung passend zu Leitung/Steckern und Einschaltstrom. Das ist keine Angabe zum vorhandenen Streifen. Je Kanal Worst-Case-Strom aus Datenblatt oder Messung (nicht pauschal Gesamtstrom/3), MOSFET-Sperrspannung mit Reserve, `I_Kanal² × R_DS(on,heiß)`, PWM-Schaltverluste, Wärmeabfuhr und Spannungsabfall prüfen. Bei großen Gate-Ladungen separaten Treiber vorsehen. Keine fünfadrigen RGBW-, Common-Cathode-Streifen, leistungsstarken nackten LED-Chips, WS2812/SK6812 oder Netzspannungsstreifen nach diesem Plan anschließen.

Farbe ist **Sollanzeige** des Hostprofils, kein Sensor für Gerätezustand. `#000000` schaltet alle Kanäle aus, Weiß belastet alle gleichzeitig. Nach einem Reset bleibt die Anzeige aus, bis der Host die Farbe neu setzt. USB-Kabelverlust ohne Board-Reset kann die letzte Farbe stehen lassen.

## Serienvertrag und Grenzen des RAW-MVP (PDF S. 10–12)

PC führt Code-Datenbank, Profile und Bedienlogik; keine Codes/letzte Farbe im ESP-Flash. UTF-8-NDJSON, je genau ein Objekt pro LF (CRLF zulässig), Felder in beliebiger Reihenfolge. Das v1-Teilschema akzeptiert nur die unten genannten unescaped ASCII-Feldnamen/-Werte, vorzeichenlose Dezimal-Ganzzahlen und ein flaches Timing-Array. Unbekannte, doppelte, fehlende oder aktionsfremde Felder werden nicht ausgeführt.

| Aktion | Zusatzfelder | Ergebnis |
|---|---|---|
| `hello` | – | `ok` mit `version:1` nach Initialisierung, sonst Fehler |
| `send_raw` | `frequency_hz`, `timings_us` | Genau ein Frame; `ok` **erst nach RMT-TX-Ende**, nicht bei Queue-Annahme, nicht als Empfangsbestätigung des TV |
| `learn_start` | – | Flankenerfassung scharf. Kein gleichzeitiger IR-TX, keine Selbstechos. |
| `capture` | – | Momentaufnahme der ersten abgeschlossenen Hüllkurve; vorher `error/no_capture`. Derselbe Frame bleibt bis Stop/Ablauf abrufbar. Nach ungültigem Frame mit Stop/Start neu scharfstellen. |
| `learn_stop` | – | Empfang aus, Aufnahme verwerfen. Automatisches Lernende nach 60 s. |
| `led` | `color:"#rrggbb"` | Drei PWM-Sollwerte gesetzt |

```json
{"version":1,"id":1,"action":"hello"}
{"id":1,"status":"ok","version":1}
{"version":1,"id":2,"action":"led","color":"#205000"}
{"id":2,"status":"ok"}
{"version":1,"id":3,"action":"capture"}
{"id":3,"status":"error","code":"not_learning"}
```

Jede Anfrage braucht `version:1`, eine numerische `id` (0…4294967295) und `action`. Antwort: dieselbe ID und `status:"ok"` oder `status:"error",code:"…"`; bei nicht sicher lesbarer ID oder Framingfehler `id:null`. Nach Reset ggf. ROM-Boottext verwerfen, neuen `hello`-Handshake mit passender ID verlangen. Host: genau ein offener Request, endlicher Timeout inklusive Übertragungsdauer, keine Wiederholung von Toggle/Power nach verlorenem ACK. Es gibt keine Deduplizierung nach ID.

* Maximal 4096 Byte vor LF und 1 s vom Beginn einer unvollständigen Zeile; Überlänge/Timeout verwirft bis zum nächsten LF, kein Ausführen eines Zeilenrests. Ausgaben und RAM-Puffer sind ebenfalls begrenzt.
* TX: 20 000…60 000 Hz, ca. 1/3 Träger-Tastgrad. 1…256 abwechselnde **Mark, Space, Mark, …** in µs (1…30 000 je Dauer, insgesamt ≤ 250 000 µs). Gerade und ungerade Längen zulässig. Keine Wiederholung. RMT-Kanal 0 mit 1-µs-Zeitbasis; Idle Low. Bei unklarem TX-Ende Ausgang stoppen, TX bis Reset sperren; nicht blind erneut senden.
* RX: RMT-Kanal 4, Gap-Schwelle 15 ms; keine führende Pause oder abschließende Leerlaufpause im RAW-Frame. Längere Pausen teilen Frames; Überlänge, Überlauf, Störlicht oder ungünstige AGC-/Protokollkombination können Aufnahmen ungültig machen oder ganz verlieren. Beispiel für die **Form**, keine ausgelesenen Codes: `{"id":8,"status":"ok","frequency_hz":38000,"frequency_assumed":true,"timings_us":[9000,4500,560]}`. Der TSOP38238 demoduliert; **38 kHz ist angenommen, nicht gemessen**. Kurzen und gehaltenen Druck getrennt aufzeichnen, mehrere Aufnahmen vergleichen. Bei Bedarf Träger mit breitbandigem optischem Sensor/Oszilloskop bestimmen.
* Anders als der Ausblick im PDF sind Protokoll-Decoder, `send`, `press/renew/release`, Toggle-Bit-Erzeugung und ESP-seitige Repeat-Leases **nicht** implementiert. Diese Aktionen werden zurückgewiesen. Die Firmware startet nie einen Dauer-Repeat. Hardware- und Protokollabnahme bleiben getrennt.

## Buildprüfstand (nur Software)

In einer separaten WSL-Linux-Arbeitskopie für den **klassischen ESP32** kompiliert und gelinkt: PlatformIO Core 6.1.18, `espressif32@6.10.0`, Arduino-ESP32 2.0.17 (Paket `3.20017.241212+sha.dcc1105b`), Xtensa GCC 8.4.0+2021r2-patch5. Die Implementierung nutzt den zu diesem Core gehörenden ESP-IDF-RMT-Treiber; Arduino-ESP32 3.x ist kein getesteter Ersatz. Zum Nachbauen vom Projektstamm, **nur Build**, kein Port nötig:

```sh
pio run -d firmware -e esp32dev
# Native Grenzfalltests (C++11, Linux), keinerlei Target-Code ausführen:
d=$(mktemp -d)
g++ -std=c++11 -Wall -Wextra -Werror -fsanitize=address,undefined \
  firmware/checks/native.cpp firmware/src/protocol.cpp -o "$d/check" && "$d/check"
rm -rf "$d"
```

Ergebnis: Build erfolgreich; RAM 27 368 / 327 680 Byte, Flash 287 129 / 1 310 720 Byte (Linkerbericht, kein gemessener Laufzeitverbrauch). Native Tests bestanden: Feldtypen und Grenzen, ID-Korrelation, ungültige Zeilen, Timeout/Überlänge und Wiederaufsynchronisation, Mark/Space-Reihenfolge, RMT-Endmarke, Idle-Abtrennung. Keine Portöffnung, kein Upload, kein Flash und keine elektrische oder optische Messung.

**Offene Abnahme vor Anschluss bzw. Betriebsfreigabe:** Stückliste und reale Platine identifizieren; bei später separat freigegebenem Prüfstand erst AUS-Pegel bei Einschalten/Reset, Versorgung und Strombegrenzung ohne Last prüfen, dann RX, IR-TX und RGB einzeln. Oszilloskop/optischer Sensor für Träger, Tastgrad, Pulszeiten, Spitzenstrom und TX-Ende; Strom/Temperatur bei RGB-Weiß; Originalcodes beider Zielgeräte mit Position und Winkel prüfen. Reichweite 5 m, ≥ 99 % Erfolg, Sendebeginn < 50 ms, Reconnect und 24-h-Betrieb aus PDF S. 16 sind **Ziele, keine Testergebnisse**.

### Referenzen
- [ESP32-DevKitC V4 – Pin- und Versorgungsübersicht](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html), [PlatformIO-Boarddefinition esp32dev](https://docs.platformio.org/en/latest/boards/espressif32/esp32dev.html)
- [Vishay TSOP382/384 – Pinning, Application Circuit und Suitable Data Format](https://www.vishay.com/docs/82491/tsop382.pdf), [TSAL6200 – absolute Grenzwerte und Derating](https://www.vishay.com/docs/81010/tsal6200.pdf)
- [AOS AO3400A – Pinout und RDS(on) nach Gate-Spannung](https://www.aosmd.com/sites/default/files/res/datasheets/AO3400A.pdf)
- [Espressif ESP-IDF 4.4.7 – verwendeter RMT-Treiber, TX-Ende und RX-Puffer](https://github.com/espressif/esp-idf/blob/v4.4.7/components/driver/rmt.c)
