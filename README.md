# LoxBerry-Plugin-KNXtoLOX (intern: knxmqtt)

Bidirektionale KNX <-> Loxone Bruecke fuer LoxBerry ueber MQTT, optisch und
architektonisch an das MiraiPanel-Plugin angelehnt. Auf der Loxone-Seite werden
virtuelle Ein-/Ausgaenge angesprochen (`jdev/sps/io/<uuid>/<value>`), es werden
nur explizit in der Gruppenadressen-Tabelle konfigurierte Adressen ueberhaupt
verarbeitet (Allowlist-Prinzip, kein Wildcard-Traffic).

## Architektur

```
KNX-Bus -> Gira KNX/IP-Gateway ODER lokales knxd (NCN5121/CM5-Board)
        -> knx-mqtt (Go-Binary, systemd: knxmqtt.service)
        -> MQTT-Broker (LoxBerrys lokales Mosquitto)
        -> bin/bridge.js (Node, systemd: knxlox-bridge.service)
        -> Loxone virtuelle Ein-/Ausgaenge (node-lox-ws-api)
```

Zwei unabhaengige Dienste teilen sich die Arbeit:

- **knx-mqtt** (`pakerfeldt/knx-mqtt`, aus dem Quellcode gebaut - es gibt keine
  fertigen GitHub-Releases dafuer) übernimmt ausschliesslich KNX-Bus <-> MQTT.
  Konfiguration in `config/config.yaml` - wird von der Web-UI bei jedem
  Speichern komplett neu geschrieben, NIE zurueckgelesen (reines Schreibziel).
- **bin/bridge.js** (eigener Node-Daemon) übernimmt MQTT <-> Loxone. Liest
  `config/bridge.json` (eigene UI-Einstellungen, u.a. Miniserver-Nummer) und
  `config/groupaddresses.yaml` (die Zuordnungstabelle) nur beim eigenen Start -
  kein Live-Reload. Die Web-UI startet ihn deshalb automatisch neu, sobald die
  Gruppenadressen-Tabelle gespeichert wird.

Miniserver- und MQTT-Broker-Zugangsdaten werden nirgends im Plugin dupliziert,
sondern bei jedem Bedarf direkt aus LoxBerrys `config/system/general.json`
gelesen.

## Web-UI

Eine einzige Single-Page-App (`webfrontend/htmlauth/index.cgi` + `api.cgi`,
JSON-Action-Dispatch), Design 1:1 an MiraiPanels `.mp-app`-System angelehnt
(`.kx-app`-Klasse). Seiten: Uebersicht (Dienst-Status, Export/Import),
Bus-Verbindung (Gira/knxd-Umschalter, KNX-Zeitgeber), MQTT, Gruppenadressen
(Tabelle, ETS-/CSV-Import/Export, UUID-Picker), Zuordnungen (wer haengt woran,
Pruefung auf tote UUIDs), Status (Live-Aktivitaet der
letzten 50 Ereignisse, Rohlogs beider Dienste), Debug (Web-UI-eigenes Log).

### Gruppenadressen-Tabelle

Jede Zeile: `addr` (KNX-Gruppenadresse), `dpt` (Freitext, z.B. "9.001" -
keine feste Liste, da reale ETS-Projekte weit mehr Subtypen enthalten als
sich sinnvoll vorab pflegen liessen), `label`, sowie zwei getrennte
Loxone-UUID-Felder:

- `lox_input_uuid`: KNX-Zustand geaendert -> wird per `jdev/sps/io` auf diese
  UUID geschrieben (Kommando-Ziel, meist ein virtueller Eingang).
- `lox_output_uuid`: diese Loxone-Zustands-UUID wird per WebSocket beobachtet;
  Aenderungen werden als KNX-Bus-Schreibbefehl publiziert. **Wichtig**: das
  muss die tatsaechliche Zustands-UUID sein (z.B. `states.active` bei einem
  Schalter), nicht die UUID der Steuerung selbst - der eingebaute UUID-Picker
  unterscheidet das bereits (zwei getrennte Listen fuer Eingang/Ausgang).

Optionale Felder pro Zeile (Spalte "Optionen" in der Web-UI):

- `read_interval` (Sekunden, min. 10): GA zyklisch vom Bus lesen
  (GroupValueRead, Ersatz fuer Loxones ReadStateTime).
- `cyclic` (Sekunden, min. 10): letzten bekannten Ausgangswert zyklisch
  erneut senden (Ersatz fuer Loxones Cyclic).
- `send_on_connect`: Loxone-Wert auch direkt nach jeder (Re-)Verbindung
  senden (siehe unten).

### Seite "Zuordnungen"

In Loxone Config ist bei dieser Bridge nichts von der KNX-Anbindung zu sehen -
die Zuordnung steht nur in der Tabelle. Die Seite "Zuordnungen" macht sie
nachvollziehbar: jede Gruppenadresse mit Raum, Kategorie und Bausteinname
beider Richtungen (aufgeloest ueber `LoxAPP3.json`, api.cgi `action=mappings`),
nach Raum gruppiert, durchsuchbar (Adresse, Bezeichnung, Raum, Baustein,
UUID), als CSV exportierbar und druckbar, mit den letzten Werten je Richtung
(`/dev/shm/knxmqtt-live.json`, von der Bridge geschrieben, `action=live_values`).

Pruefung je Zeile:

- Loxone -> KNX: Zustands-UUID gefunden = ok; UUID fehlt im Miniserver
  (Baustein geloescht/neu angelegt) = Fehler; Steuerungs- statt Zustands-UUID
  = Fehler (meldet nie Aenderungen).
- KNX -> Loxone: Steuerung gefunden = ok; nicht in der Strukturdatei = nur
  Hinweis, weil virtuelle Eingaenge ohne Visualisierung dort nicht stehen,
  aber trotzdem erreichbar sind; Zustands- statt Steuerungs-UUID = Hinweis.

Die Strukturdatei wird wie beim UUID-Picker bis zu 1 h zwischengespeichert;
"Struktur neu laden" holt sie frisch vom Miniserver.

### Verhalten Loxone <-> KNX (`bin/bridge.js`, `bin/bridgeLogic.js`)

- **Kein Schreiben beim (Re-)Connect:** Loxone schickt nach jeder
  Authentifizierung alle Zustaende. Die Bridge merkt sich je UUID den
  letzten Wert (auch ueber einen Bridge-Neustart, in `/dev/shm`, nicht
  ueber einen Reboot) und sendet nur echte Aenderungen. Ein Wert, der sich
  waehrend der Trennung geaendert hat, wird nach dem Reconnect gesendet.
- **Leseanfragen:** nach jeder Loxone-Verbindung (also auch beim Start)
  fuer alle Eingangs-GAs, plus zyklisch per `read_interval`. Gedrosselt auf
  `read_rate` Telegramme/s (Standard 10).
- **Zweiter Rueckweg ohne sichtbaren Baustein:** Topic
  `knxlox/write/<ga>` mit Klartextwert (Prefix in `bridge.json`
  `mqtt_write_prefix`). Loxone-Befehl ueber einen virtuellen Ausgang und das
  LoxBerry-MQTT-Gateway: `publish knxlox/write/1/2/3 <v>`. Nur GAs aus der
  Tabelle, DPT aus der Tabelle; retained Nachrichten werden verworfen.
- **Echo-Unterdrueckung:** ein Wert, der gerade vom Bus kam, wird nicht
  innerhalb von `echo_window_ms` (Standard 1000) wieder auf dieselbe GA
  geschrieben (Byte-Vergleich).
- **Heartbeat:** alle `heartbeat_interval` s wird geprueft, ob MQTT, Loxone
  und `knxmqtt.service` laufen und innerhalb von `knx_timeout` s (Standard
  300, 0 = aus) ein Telegramm vom Bus kam. Jedes Bus-Telegramm zaehlt
  (Abo `knx/+/+/+`, an Loxone geht trotzdem nur die Tabelle). Weil Verkehr
  von der Nutzung abhaengt, liest die Bridge zusaetzlich in jedem Intervall
  die Pruefadresse `heartbeat_probe_addr` (ein Geraet mit Lesen-Flag) - die
  Antwort beweist den ganzen Weg bis zum Bus-Geraet. Nur dann zaehlt die Bridge auf
  dem virtuellen Eingang `heartbeat_uuid` hoch; Loxone ueberwacht den
  Zaehler per Watchdog. Zustand auch auf der Status-Seite.
- **Stoerungsprotokoll:** Beginn, Ende, Gruende und der Zustand beim Beginn
  (letztes KNX-Telegramm, MQTT, Loxone, knx-mqtt) jeder Stoerung, je eine
  Zeile in `bridge.log` und die letzten 20 auf der Status-Seite
  (`/dev/shm/knxmqtt-incidents.json`, uebersteht Plugin-Updates und
  Bridge-Neustarts, keinen Reboot). Alle Zeilen in `bridge.log` tragen
  Datum und Uhrzeit. Bei KNX-Aussetzern zusaetzlich in `knxmqtt.log` nach
  `Lost connection to KNX` suchen: dann hat das Gateway den Tunnel beendet.
- **KNX-Waechter** (`bin/knxgw.js`, `KnxSupervisor`): knx-mqtt beendet sich,
  wenn der Tunnelaufbau scheitert (auch bei `E_NO_MORE_CONNECTIONS`, das es
  nur als "response timeout" meldet). Die Bridge prueft dann vor jedem
  (Neu-)Start direkt am Gateway, ob es antwortet und ein Tunnel frei ist,
  und wartet sonst zunehmend laenger (30 s, 1 min, 2 min, dann 5 min). Laeuft
  knx-mqtt, kommt aber laenger als `knx_timeout` kein Telegramm, wird es
  einmal neu gestartet. systemd startet knx-mqtt nur noch als Sicherheitsnetz
  (1-10 min, `RestartSteps`). Die Status-Seite zeigt die eingerichteten
  Tunneladressen (KNXnet/IP-Geraeteverwaltung, PID 53), welche frei/belegt
  sind, eine Warnung bei Werkseinstellung (alle Tunnel gleiche Adresse, z.B.
  15.15.255 = nur ein Tunnel nutzbar) und die letzten Eingriffe.

### KNX/IP-Schnittstelle

Funktioniert mit jeder KNXnet/IP-Schnittstelle bzw. jedem KNX/IP-Router
(Tunneling). Die Schnittstelle muss mit der ETS in Betrieb genommen sein:
physikalische Adresse passend zur Linie, fuer jeden Tunnel eine eigene freie
Adresse und eine feste IP-Adresse. Beispiel Gira KNX IP-Schnittstelle 2168 00:
4 Tunnel, im Auslieferungszustand alle mit 15.15.255 - dann ist nur einer
nutzbar. Bei dieser Applikation zeigt die ETS 6 keinen Parameter fuer die
Tunneladressen; sie sind die Geraeteeigenschaft "zusaetzliche physikalische
Adressen" (KNXnet/IP-Parameterobjekt, PID 53) und lassen sich ueber die
KNXnet/IP-Geraeteverwaltung setzen.

Hinweis zu knx-mqtt: es veroeffentlicht eingehende GroupValueRead-Telegramme
(entgegen seinem README) auf dem normalen Werte-Topic mit leerem Payload.
Deshalb `ignoreReadCommands: true` und ein fester knx-mqtt-Commit in
`postroot.sh` (`KNXMQTT_COMMIT`). Ein GroupValueResponse kann knx-mqtt nicht
senden - Leseanfragen vom Bus fuer GAs, die Loxone "besitzt", beantwortet
die Bridge daher (noch) nicht.

### DPT-Codec (`bin/dptCodec.js`)

Dispatcht nach KNX-Hauptgruppe (Zahl vor dem Punkt), nicht nach exaktem
Subtyp - deckt damit praktisch jeden real vorkommenden DPT ab, ohne ihn
einzeln zu kennen: 1.x (bool), 3.x (4-Bit), 5.x (8-Bit, 5.001 mit
Prozent-Skalierung), 6.x (8-Bit signed), 7.x/8.x (16-Bit), 9.x (KNX-Float16),
10.x (Uhrzeit; an Loxone als Sekunden seit Mitternacht), 11.x (Datum; an
Loxone als JJJJMMTT), 12.x/13.x (32-Bit), 14.x (IEEE-754-Float),
16.000/16.001 (14-Byte-Text ASCII/Latin-1), 17.x/18.x/20.x (Szene/Enum,
1 Byte roh), 232.600 (RGB; Loxone-Format BBBGGGRRR in Prozent, ausserdem
`hsv(h,s,v)`, `rgb(r,g,b)`, `#RRGGBB`). Ungueltige Werte (NaN, leerer Text,
zu kurzer Payload) werden in beide Richtungen verworfen statt als 0
gesendet. Unbekannte Hauptgruppen fallen auf Rohbyte-Durchreichung zurueck
statt zu werfen.

**Leitungsformat:** knx-go (unter knx-mqtt) legt das erste Datenbyte immer
in das 6-Bit-Feld des APCI-Oktetts - in beide Richtungen. Bei DPTs ueber
6 Bit kommt deshalb ein fuehrendes `00` mit (`00 0C 33` = 21,5 °C) und muss
bei `/write-bytes` auch mitgesendet werden; DPT 1/2/3 haben nur dieses eine
Byte. `encodeWire()`/`decodeWire()` erledigen das, `encode()`/`decode()`
arbeiten mit den reinen Wert-Bytes.

Tests ohne Bus: `node --test test/*.test.js` (bzw. `npm test` in `bin/`).

## MQTT über TLS

Web-UI, Seite "MQTT", Karte "Verschlüsselung (TLS)" - gleiches Konzept wie
MiraiBase, abfallio, froniusmqtt und EaseeMQTT, ohne Terminal. Gilt für
**beide** Dienste: knx-mqtt (über `config.yaml`) und die Loxone-Bridge
(`bin/bridge.js`). Logik in `bin/mqtttls.js` (aus abfallio übernommen).

- Schalter "MQTT über TLS", TLS-Port (Standard 8883). Host und Zugangsdaten
  kommen weiter aus LoxBerrys `general.json`.
- "Broker-Adresse laut Zertifikat": nur nötig, wenn das Broker-Zertifikat auf
  eine andere IP bzw. einen anderen Namen ausgestellt ist als der Host aus
  `general.json` (z.B. dort `localhost`, Zertifikat auf die LAN-IP). knx-mqtt
  kann keinen abweichenden Servernamen prüfen, deshalb verbinden sich beide
  Dienste dann direkt mit dieser Adresse.
- Broker- bzw. CA-Zertifikat hochladen (.pem/.crt/.der). Es wird geprüft und
  als `mqtt-ca.pem` im Config-Ordner abgelegt und beim Plugin-Update
  mitgesichert. knx-mqtt bekommt es als `tlsCa` (mit leerem `tlsCert`/
  `tlsKey` - knx-mqtt wendet die CA sonst nicht an). Ohne Upload gelten die
  öffentlichen Zertifizierungsstellen.
- Zertifikate werden immer geprüft, mindestens TLS 1.2.
- Nach Upload/Entfernen bzw. Ändern **speichern**: erst dann wird
  `config.yaml` neu geschrieben und beide Dienste neu gestartet.
- "Verbindung testen" verbindet sich einmal mit den gespeicherten
  Einstellungen und meldet Fehler als verständlichen Satz. Auf der
  Kommandozeile: `node bin/mqtttls.js mqtt-test <Config-Ordner>`.

Schreibende Aufrufe von `api.cgi` verlangen den Header `X-KNXtoLOX: 1`
(Schutz gegen Cross-Site-Requests von fremden Webseiten).

## ETS-Projekt-Import (`bin/knxproj_import.py`)

Liest Gruppenadressen/DPT/Namen einmalig aus einer `.knxproj`-Datei aus
(offline, keine laufende ETS-Kopplung). Der unverschluesselte Fall ist ueber
Standard-ZIP+XML-Parsing abgedeckt.

**Wichtig:** Ist das Projekt in ETS mit einem Passwort geschuetzt,
unterscheidet sich das Verschluesselungsschema je nach ETS-Version und ist
nicht vollstaendig oeffentlich dokumentiert. Das Skript versucht den
Standardfall (AES-ZIP via `pyzipper`) - schlaegt das fehl, liefert es eine
klare Fehlermeldung statt falscher Daten.

## KNX-Zeitgeber

Optional: pusht die LoxBerry-Systemzeit einmal pro Minute auf zwei
konfigurierbare Gruppenadressen (DPT 10.001 Uhrzeit, DPT 11.001 Datum) -
leer lassen = deaktiviert.

## Konfiguration sichern & wiederherstellen

Export/Import buendelt Bus-/MQTT-Einstellungen UND die komplette
Gruppenadressen-Tabelle in einer Datei (z.B. vor einer Neuinstallation).
Enthaelt keine Zugangsdaten - die kommen ohnehin aus LoxBerry selbst.

## Installation

1. Plugin als ZIP ueber "Plugin installieren" hochladen.
2. `postroot.sh` baut `knx-mqtt` aus dem Quellcode (braucht Internetzugriff
   fuer `go.dev`/GitHub), installiert `knxd`+`knxd-tools`, richtet beide
   systemd-Dienste ein.
3. Unter "Bus-Verbindung": Gira-Gateway ODER knxd auswaehlen und
   konfigurieren, Verbindung testen.
4. Unter "Gruppenadressen": ETS-Projekt oder CSV importieren, Loxone-Ziele
   per UUID-Picker zuweisen.
5. Unter "Status": Live-Aktivitaet pruefen, ob Ereignisse tatsaechlich
   durchlaufen.

## Bekannte offene Punkte

- knxd's tatsaechliche `KNXD_OPTS`-Flag-Syntax (`api.cgi build_knxd_opts()`)
  ist noch nicht auf einem echten NCN5121-Board verifiziert.
- Der KNXnet/IP-Verbindungstest (`action=knx_test`, Unicast-SEARCH_REQUEST)
  ist noch nicht gegen alle Zielgeraetetypen verifiziert.
- MQTT-Passwort liegt (wie bei knx-mqtt vorgegeben) im Klartext in
  `config.yaml`.
- GroupValueRead vom Bus beantworten (GAs, die Loxone "besitzt"): braucht
  einen knx-mqtt-Fork mit Response-Befehl.
- Eigener Miniserver-Benutzer mit minimalen Rechten statt des Admin-Kontos
  aus LoxBerrys `general.json`.
- Mehrsprachigkeit der Web-UI: aktuell nur Deutsch.

## Lizenz

MIT, siehe [LICENSE](LICENSE). Drittanbieter-Abhängigkeiten stehen in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
