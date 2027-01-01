'use strict';

const fs   = require('fs');
const path = require('path');
const yaml = require('js-yaml');
const mqtt = require('mqtt');
const dptCodec = require('./dptCodec');
const {
  toBool, toInterval, LoxChangeFilter, EchoGuard, ReadQueue, assessHealth, isGroupAddress, valueTopicAddr,
  IncidentTracker, KnxSupervisor, parseSystemdTime,
} = require('./bridgeLogic');
const knxgw = require('./knxgw');
const { execFile } = require('child_process');
const loxberrylog = require('./loxberrylog');
const mqtttls = require('./mqtttls');

// ── Pfade: LoxBerry vs. lokale Entwicklung ─────────────────
// Gleiches Muster wie MiraiPanel/bin/bridge.js: auf LoxBerry liegen bin/ und
// config/ in getrennten Systemverzeichnissen, im Entwicklungs-Checkout sind
// sie Geschwister-Ordner neben bin/.
const LBHOMEDIR = process.env.LBHOMEDIR || '';
const PLUGIN_FOLDER = path.basename(__dirname); // 'knxmqtt' auf LoxBerry, 'bin' lokal (dort ungenutzt)

// Macht LoxBerrys "Log-Level"-Schalter (Plugin-Verwaltung) fuer die
// hochfrequenten Zeilen ([knx]/[cmd]/[latenz], je Telegramm/Befehl EINE
// Zeile) nutzbar - real bestaetigt als Hauptursache fuer unkontrolliertes
// Wachstum von bridge.log (2026-09-18). Siehe bin/loxberrylog.js.
const logLevel = loxberrylog.create(PLUGIN_FOLDER, LBHOMEDIR);
const CFG_DIR = LBHOMEDIR
  ? path.join(LBHOMEDIR, 'config', 'plugins', PLUGIN_FOLDER)
  : path.join(__dirname, '..', 'config');
const DATA_DIR = LBHOMEDIR
  ? path.join(LBHOMEDIR, 'data', 'plugins', PLUGIN_FOLDER)
  : path.join(__dirname, '..', 'data');

const PATHS = {
  bridgeCfg: path.join(CFG_DIR, 'bridge.json'),
  knxCfg:    path.join(CFG_DIR, 'config.yaml'),
  gaFile:    path.join(CFG_DIR, 'groupaddresses.yaml'),
  // /dev/shm statt data/-Verzeichnis: /dev/shm ist unter Linux ein
  // RAM-Dateisystem (tmpfs), auf praktisch jedem System vorhanden -
  // Schreibvorgaenge landen nie auf der SD-Karte/eMMC, unabhaengig davon,
  // welches Speichermedium hinter LoxBerrys eigenen config/data/log-
  // Verzeichnissen steckt (das ist plattform-/installationsabhaengig und
  // nicht garantiert). Damit kein Ereignis-Puffer/Drossel mehr noetig -
  // RAM-Schreibvorgaenge sind praktisch kostenlos, jedes Ereignis schreibt
  // direkt.
  activity: '/dev/shm/knxmqtt-activity.json',
  // Letzte Loxone-Ausgangswerte (Punkt 1, siehe bridgeLogic.LoxChangeFilter).
  // Bewusst ebenfalls /dev/shm: ueberlebt einen Neustart der Bridge (dann
  // werden echte Aenderungen waehrend der Auszeit erkannt), aber KEINEN
  // Reboot - nach einem Reboot gibt es keine veralteten Werte.
  loxValues: '/dev/shm/knxmqtt-loxvalues.json',
  // Gesamtzustand fuer die Status-Seite (Punkt 8), von api.cgi gelesen.
  health: '/dev/shm/knxmqtt-health.json',
  // Stoerungsprotokoll (Beginn/Ende/Grund). /dev/shm uebersteht ein
  // Plugin-Update (dabei legt LoxBerry den Log-Ordner neu an), aber keinen
  // Reboot.
  incidents: '/dev/shm/knxmqtt-incidents.json',
  // KNX-Waechter: Gateway-/Tunnelstatus und letzte Eingriffe (Status-Seite)
  supervisor: '/dev/shm/knxmqtt-supervisor.json',
  // Letzte Werte je Zuordnung fuer die Seite "Zuordnungen" (api.cgi
  // action=mappings): was kam zuletzt vom Bus, was ging an Loxone, welcher
  // Loxone-Zustand kam, was ging auf den Bus - jeweils mit Zeit.
  live: '/dev/shm/knxmqtt-live.json',
};

// Live-Aktivitaet fuer die Status-Seite: Ringpuffer der letzten Ereignisse
// (beide Richtungen), als Datei geschrieben, da api.cgi (Perl-Prozess) nicht
// direkt auf den In-Memory-Zustand dieses Node-Prozesses zugreifen kann.
const ACTIVITY_MAX = 50;
let activity = [];
// addr -> label, befuellt in main() aus groupaddresses.yaml - erlaubt
// recordActivity() den Anzeigenamen mitzuloggen, ohne dass jeder Aufrufer
// selbst durch gaRows suchen muss.
let addrLabels = new Map();

// "YYYY-MM-DD HH:MM:SS" in LOKALER Zeit (nicht toISOString() - das ist immer
// UTC). Frueher wurde toISOString() verwendet, wodurch die "Zeit"-Spalte der
// Live-Aktivitaet 2h hinter der tatsaechlichen (Sommerzeit-)Ortszeit lag -
// besonders sichtbar bei den Zeitgeber-Eintraegen, deren WERT-Spalte schon
// korrekt lokale Zeit zeigt (toLocaleTimeString() in publishSystemTime()) -
// beide Spalten zeigten dieselbe Sekunde, aber mit 2h Differenz.
function pad2(n) { return String(n).padStart(2, '0'); }
function localTimestamp() {
  return localTimestampOf(new Date());
}
function localTimestampOf(d) {
  return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' +
    pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());
}

// Jede Logzeile mit Datum und Uhrzeit: bridge.log hatte bisher keine
// Zeitstempel, ein Ausfall liess sich darin zeitlich nicht finden
// (2027-01-01, Stoerung um 19:49).
for (const m of ['log', 'info', 'warn', 'error']) {
  const orig = console[m].bind(console);
  console[m] = (...args) => orig(localTimestamp(), ...args);
}

function recordActivity(direction, addr, dpt, value, labelOverride) {
  const label = labelOverride || addrLabels.get(addr) || '';
  activity.unshift({ ts: localTimestamp(), direction, addr, label, dpt, value: String(value) });
  if (activity.length > ACTIVITY_MAX) activity.length = ACTIVITY_MAX;
  try {
    fs.writeFileSync(PATHS.activity, JSON.stringify(activity));
  } catch (e) {
    console.warn('[activity] Konnte activity.json nicht schreiben:', e.message);
  }
}

// ── Letzte Werte je Zuordnung (Seite "Zuordnungen") ─────────────────────────
//   knx:    GA      -> zuletzt vom Bus empfangener (dekodierter) Wert
//   cmd:    UUID    -> zuletzt an Loxone gesendeter Wert (lox_input_uuid)
//   lox:    UUID    -> zuletzt von Loxone gemeldeter Zustand (lox_output_uuid)
//   knxout: GA      -> zuletzt auf den Bus geschriebener Wert
// Gebuendelt geschrieben (hoechstens alle 2 s), nicht bei jedem Ereignis.
const live = { knx: {}, cmd: {}, lox: {}, knxout: {} };
let liveSaveTimer = null;
function recordLive(kind, key, value) {
  live[kind][key] = { v: String(value), ts: localTimestamp() };
  if (liveSaveTimer) return;
  liveSaveTimer = setTimeout(() => {
    liveSaveTimer = null;
    try { fs.writeFileSync(PATHS.live, JSON.stringify(live)); }
    catch (e) { console.warn('[live] Konnte live.json nicht schreiben:', e.message); }
  }, 2000);
}

function loadJson(file) {
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

function loadYaml(file) {
  return yaml.load(fs.readFileSync(file, 'utf8')) || {};
}

// groupaddresses.yaml existiert auf einer frischen Installation noch NICHT -
// sie wird erst beim ersten Speichern der Tabelle über die Web-UI angelegt
// (siehe api.cgi save_ga_rows()). Das ist der Normalfall direkt nach der
// Installation, kein Fehler - "keine Gruppenadresse konfiguriert" statt
// process.exit(1), sonst startet die Bridge nach jeder frischen Installation
// nie (bis der Nutzer einmal die - dann noch leere - Tabelle speichert).
function loadYamlOptional(file) {
  try {
    return yaml.load(fs.readFileSync(file, 'utf8')) || {};
  } catch (e) {
    if (e.code === 'ENOENT') return {};
    throw e;
  }
}

let cfg, knxCfg, gaRows;
try {
  cfg    = loadJson(PATHS.bridgeCfg);
  knxCfg = loadYamlOptional(PATHS.knxCfg);
  gaRows = (loadYamlOptional(PATHS.gaFile).groupaddresses) || [];
} catch (e) {
  console.error('[config] Fehler beim Laden der Konfiguration:', e.message);
  process.exit(1);
}

// ── Miniserver- und MQTT-Zugangsdaten aus der LoxBerry-Systemkonfiguration ──
// Identisches Prinzip wie MiraiPanel: das Plugin speichert nur die
// Miniserver-Nummer (bridge.json → loxone.msno); Host/User/Pass für
// Miniserver UND MQTT-Broker stammen aus general.json, damit sie nicht
// doppelt gepflegt werden müssen. Die Go-Engine (knx-mqtt) bekommt ihre
// eigene Sicht auf denselben Broker separat über config.yaml (dort von
// api.cgi bei jedem Speichern aus general.json synchronisiert) — der
// Node-Bridge hier liest die Broker-Zugangsdaten NICHT aus config.yaml,
// nur topicPrefix/qos (siehe main()).
function readGeneralJson() {
  const home = process.env.LBHOMEDIR || '/opt/loxberry';
  const generalPath = path.join(home, 'config', 'system', 'general.json');
  return JSON.parse(fs.readFileSync(generalPath, 'utf8'));
}

function loadMiniserverConn(msno) {
  if (!msno) throw new Error('Keine Miniserver-Nummer (loxone.msno) in bridge.json konfiguriert');
  const general = readGeneralJson();
  const msSection = general.Miniserver || general.Miniservers;
  const ms = msSection && (msSection[msno] || msSection[String(msno)]);
  if (!ms) throw new Error(`Miniserver #${msno} nicht in LoxBerry general.json gefunden`);
  const host = ms.Ipaddress || ms.IPAddress;
  if (!host) throw new Error(`Miniserver #${msno}: IP-Adresse nicht gefunden`);
  return {
    host,
    port: ms.Port || 80,
    user: ms.Admin_raw || ms.Admin || '',
    pass: ms.Pass_raw || ms.Pass || '',
  };
}

function loadMqttConn() {
  const general = readGeneralJson();
  const m = general.Mqtt;
  if (!m || !m.Brokerhost) throw new Error('MQTT Gateway ist in LoxBerry nicht konfiguriert (general.json → Mqtt.Brokerhost)');
  return {
    host: m.Brokerhost,
    port: parseInt(m.Brokerport, 10) || 1883,
    user: m.Brokeruser || undefined,
    pass: m.Brokerpass || undefined,
  };
}

// ── Gruppenadressen-Tabelle → zwei Allowlist-Maps ──────────
// Entspricht MiraiPanels buildStateFilter()-Prinzip: nur was hier explizit
// konfiguriert ist, wird überhaupt verarbeitet/weitergeleitet.
//   inputMap:  KNX-Gruppenadresse -> {uuid, dpt}   (KNX-Zustand -> Loxone schreiben)
//   outputMap: Loxone-State-UUID  -> {addr, dpt, sendOnConnect}   (Loxone-Zustand -> KNX-Bus schreiben)
function buildMaps(rows) {
  const inputMap = new Map();
  const outputMap = new Map();
  for (const row of rows) {
    if (!row || !row.addr) continue;
    if (row.lox_input_uuid) {
      inputMap.set(row.addr, {
        uuid: row.lox_input_uuid.toLowerCase(),
        dpt: row.dpt,
        readInterval: toInterval(row.read_interval, 10),
      });
    }
    if (row.lox_output_uuid) {
      outputMap.set(row.lox_output_uuid.toLowerCase(), {
        addr: row.addr,
        dpt: row.dpt,
        sendOnConnect: toBool(row.send_on_connect),
      });
    }
  }
  return { inputMap, outputMap };
}

function joinTopic(prefix, addr) {
  const p = prefix.endsWith('/') ? prefix : prefix + '/';
  return p + addr;
}

async function main() {
  console.log('[bridge] KNXtoLOX Node-Bridge (MQTT<->Loxone) startet');
  console.log('[bridge] CFG_DIR:', CFG_DIR);

  const loxConn  = loadMiniserverConn(cfg.loxone && cfg.loxone.msno);
  const mqttConn = loadMqttConn();
  console.log(`[bridge] Miniserver: ${loxConn.host}:${loxConn.port}`);
  // TLS-Einstellungen aus bridge.json (Web-UI, Seite MQTT), siehe mqtttls.js
  const mqttTarget = mqtttls.brokerTarget(cfg, mqttConn);
  const mqttOpts = mqtttls.connectOptions(CFG_DIR, mqttTarget);
  console.log(`[bridge] MQTT-Broker: ${mqttTarget.broker}`);
  if (!mqttTarget.tls) console.warn('[mqtt] Verbindung unverschluesselt - TLS wird empfohlen (Web-UI, Seite MQTT)');

  const topicPrefix = (knxCfg.mqtt && knxCfg.mqtt.topicPrefix) || 'knx/';
  const { inputMap, outputMap } = buildMaps(gaRows);
  for (const row of gaRows) {
    if (row && row.addr && row.label) addrLabels.set(row.addr, row.label);
  }
  console.log(`[bridge] ${inputMap.size} Gruppenadresse(n) -> Loxone (Eingang), ${outputMap.size} Loxone-Zustand(e) -> KNX (Ausgang)`);
  if (inputMap.size === 0 && outputMap.size === 0) {
    console.warn('[bridge] Keine Gruppenadresse ist einem Loxone-Ziel zugeordnet — bitte in der Gruppenadressen-Tabelle konfigurieren');
  }

  // Punkt 7: Wert, der gerade vom Bus kam, nicht sofort zurueckschreiben.
  // bridge.json echo_window_ms (Standard 1000, 0 = aus).
  const echoGuard = new EchoGuard(Number.isFinite(Number(cfg.echo_window_ms)) ? Number(cfg.echo_window_ms) : 1000);

  // Punkt 3: letzter bekannter Ausgangswert je GA (aus Loxone-Zustand oder
  // MQTT-Schreibbefehl) - Quelle fuer das zyklische Senden. Wird auch fuer
  // Werte gesetzt, die wegen Punkt 1 NICHT gesendet wurden (Initial-Dump):
  // der Wert ist bekannt, er soll nur nicht beim Connect ausgeloest werden.
  const lastOut = new Map(); // addr -> value

  // Punkt 8: Zeitpunkt + Adresse des letzten Telegramms vom Bus (beliebige GA)
  let lastKnxRx = 0;
  let lastKnxAddr = '';
  // Eigene Schreibbefehle der letzten 2 s (Adresse + Bytes). Meldet das
  // Gateway/knx-mqtt ein selbst gesendetes Telegramm zurueck, darf das NICHT
  // als Lebenszeichen zaehlen - sonst stuende der Heartbeat auf "ok", obwohl
  // ausser der Bridge niemand am Bus antwortet (z.B. Zeitgeber jede Minute).
  const ownWrites = new EchoGuard(2000);
  // Punkt 8: Pruefadresse - eine GA, deren Geraet auf Leseanfragen antwortet
  // (R-Flag, z.B. ein Aktor-Status). Die Bridge liest sie in jedem
  // Heartbeat-Intervall; die Antwort beweist den ganzen Weg LoxBerry ->
  // knx-mqtt -> Gateway -> Bus -> Geraet -> zurueck, unabhaengig davon, ob
  // gerade jemand im Haus etwas bedient. Muss NICHT in der GA-Tabelle stehen.
  const probeAddr = (() => {
    const a = String(cfg.heartbeat_probe_addr || '').trim();
    if (!a) return '';
    if (!isGroupAddress(a)) { console.warn(`[heartbeat] Pruefadresse "${a}" ist keine Gruppenadresse (x/y/z), ignoriert`); return ''; }
    return a;
  })();

  // ── MQTT Client ────────────────────────────────────────────
  const mqttClient = mqtt.connect({
    ...mqttOpts,
    username: mqttConn.user,
    password: mqttConn.pass,
    clientId: 'knxlox-bridge',
    clean: true,
    reconnectPeriod: 5000,
  });

  // Abo ALLER Bus-Telegramme (<prefix>+/+/+), lokal gefiltert: weitergeleitet
  // an Loxone wird weiterhin nur, was in inputMap steht (Allowlist). Jedes
  // Telegramm zaehlt aber als Lebenszeichen des Busses fuer den Heartbeat
  // (Punkt 8) - frueher wurden nur die Tabellen-GAs abonniert, dann hing die
  // Ausfallerkennung davon ab, ob gerade jemand im Haus eine davon benutzt.
  // Eigene Befehle (".../read", ".../write-bytes") haben eine Ebene mehr und
  // fallen nicht darunter. KNX-Buslast ist gering (wenige Telegramme/s).
  const busTopic = joinTopic(topicPrefix, '+/+/+');

  // Punkt 6: zweiter Rueckweg Loxone -> KNX ohne beobachtete State-UUID.
  // Loxone (virtueller Ausgang ueber das LoxBerry-MQTT-Gateway) publiziert
  // den Klartextwert auf <writePrefix><ga>, z.B. "knxlox/write/1/2/3" = "21.5".
  // Nur GAs aus der Tabelle (mit DPT) werden angenommen; der DPT kommt aus
  // der Tabelle. Gleiche Werte nacheinander werden NICHT unterdrueckt
  // (Taster/Impulse), nur Echos (Punkt 7).
  const writePrefix = (() => {
    const p = (cfg.mqtt_write_prefix || 'knxlox/write/').trim();
    return p.endsWith('/') ? p : p + '/';
  })();
  const gaDpt = new Map();
  for (const row of gaRows) {
    if (row && row.addr && row.dpt && !gaDpt.has(row.addr)) gaDpt.set(row.addr, row.dpt);
  }
  if (writePrefix.startsWith(topicPrefix.endsWith('/') ? topicPrefix : topicPrefix + '/')) {
    console.warn(`[mqtt] mqtt_write_prefix "${writePrefix}" liegt unter dem knx-mqtt-Prefix "${topicPrefix}" - bitte einen eigenen Prefix waehlen`);
  }

  mqttClient.on('connect', () => {
    console.log('[mqtt] Verbunden mit Broker');
    const qos = (knxCfg.mqtt && knxCfg.mqtt.qos) || 0;
    mqttClient.subscribe(writePrefix + '#', { qos }, (err) => {
      if (err) console.error('[mqtt] Abo fuer Schreibbefehle fehlgeschlagen:', err.message);
      else console.log(`[mqtt] Schreibbefehle auf ${writePrefix}<ga> aktiv (${gaDpt.size} GA(s) mit DPT)`);
    });
    mqttClient.subscribe(busTopic, { qos }, (err) => {
      if (err) console.error('[mqtt] Abo fehlgeschlagen:', err.message);
      else console.log(`[mqtt] Bus-Telegramme abonniert (${busTopic}), ${inputMap.size} davon -> Loxone`);
    });
    // Pruefadresse sofort lesen, damit der erste Heartbeat schon eine Antwort hat
    if (probeAddr) readQueue.enqueue(probeAddr);
  });

  // Punkt 2: Leseanfragen (GroupValueRead) ueber knx-mqtt "<prefix><ga>/read".
  // Die Antwort kommt als normaler Wert auf dem abonnierten GA-Topic an und
  // geht wie jeder andere Bus-Wert an Loxone.
  //   - nach jeder Loxone-Authentifizierung (also auch beim Bridge-Start) fuer
  //     alle Eingangs-GAs, abschaltbar mit bridge.json read_on_connect: false
  //   - zyklisch fuer Zeilen mit read_interval (Sekunden, min. 10)
  //   - gedrosselt auf read_rate Telegramme/s (Standard 10)
  const readQueue = new ReadQueue(
    Number(cfg.read_rate) || 10,
    (addr) => {
      mqttClient.publish(joinTopic(topicPrefix, addr) + '/read', '', { qos: (knxCfg.mqtt && knxCfg.mqtt.qos) || 0, retain: false });
      if (logLevel.enabled(logLevel.DEBUG)) console.log(`[knx] Leseanfrage ${addr}`);
    },
    () => mqttClient.connected,
  );
  const readOnConnect = cfg.read_on_connect === undefined ? true : toBool(cfg.read_on_connect);
  function readAllInputs(reason) {
    if (!readOnConnect || inputMap.size === 0) return;
    readQueue.enqueue([...inputMap.keys()]);
    console.log(`[knx] ${inputMap.size} Leseanfrage(n) eingereiht (${reason})`);
  }
  for (const [addr, t] of inputMap) {
    if (!t.readInterval) continue;
    setInterval(() => readQueue.enqueue(addr), t.readInterval * 1000);
    console.log(`[knx] ${addr}: zyklische Leseanfrage alle ${t.readInterval} s`);
  }

  function handleMqttWrite(topic, message, packet) {
    const addr = topic.slice(writePrefix.length);
    // Retained-Nachrichten wuerden nach jedem Bridge-Neustart erneut auf den
    // Bus geschrieben (gleiches Problem wie Punkt 1) - deshalb verworfen.
    if (packet && packet.retain) {
      console.warn(`[mqtt] ${topic}: retained Schreibbefehl ignoriert (bitte ohne Retain publizieren)`);
      return;
    }
    const dpt = gaDpt.get(addr);
    if (!dpt) {
      console.warn(`[mqtt] ${topic}: GA "${addr}" nicht in der Gruppenadressen-Tabelle (oder ohne DPT), ignoriert`);
      return;
    }
    const value = message.toString('utf8').trim();
    lastOut.set(addr, value);
    publishToKnx(addr, dpt, value, 'mqtt->knx');
  }

  // KNX-Zustand -> Loxone. Payload-Format: config.yaml erzwingt
  // outgoingMqttMessage.type=bytes (das Binary verweigert den Start mit
  // type=json/value/..., solange kein ETS-Adressbuch importiert ist — siehe
  // Kommentar in config.yaml.default). Bei type=bytes ist der Payload DIREKT
  // der rohe KNX-Bytestring (kein JSON, kein base64), die Gruppenadresse
  // steckt stattdessen im Topic-Pfad, deshalb hier ueber valueTopicAddr()
  // statt ueber ein JSON-Feld aufgeloest.
  mqttClient.on('message', (topic, message, packet) => {
    if (topic.startsWith(writePrefix)) { handleMqttWrite(topic, message, packet); return; }
    const addr = valueTopicAddr(topicPrefix, topic);
    if (!addr) return;
    if (ownWrites.isEcho(addr, message)) {
      if (logLevel.enabled(logLevel.DEBUG)) console.log(`[knx] ${addr}: Echo eines eigenen Telegramms, zaehlt nicht als Lebenszeichen`);
    } else {
      lastKnxRx = Date.now(); // jedes fremde Bus-Telegramm = Lebenszeichen (Punkt 8)
      lastKnxAddr = addr;
    }
    const target = inputMap.get(addr);
    if (!target) return; // nicht in der Tabelle -> nur Lebenszeichen

    // Leerer Payload = GroupValueRead vom Bus (knx-mqtt veroeffentlicht Reads
    // entgegen README auf dem normalen Werte-Topic, nicht auf ".../read") -
    // normalerweise schon per ignoreReadCommands: true unterdrueckt, hier als
    // zweite Absicherung (z.B. alte config.yaml). Ebenso nichts senden, wenn
    // der Codec keinen gueltigen Wert liefert (zu kurzer Payload o.ae.) -
    // sonst kommt "jdev/sps/io/<uuid>/null" bei Loxone an.
    if (!message || message.length === 0) {
      if (logLevel.enabled(logLevel.DEBUG)) console.log(`[knx] ${addr}: leerer Payload (Leseanfrage), ignoriert`);
      return;
    }
    echoGuard.noteBusValue(addr, message);
    // decodeWire: knx-mqtt liefert bei DPTs > 6 Bit ein fuehrendes Byte mit
    // (6-Bit-Feld des APCI-Oktetts), siehe dptCodec.js "Leitungsformat".
    const value = dptCodec.decodeWire(target.dpt, message);
    if (value === null || value === undefined || (typeof value === 'number' && !Number.isFinite(value))) {
      console.warn(`[knx] ${addr}: Payload ${message.toString('hex')} nicht als DPT ${target.dpt} dekodierbar, ignoriert`);
      return;
    }
    recordActivity('knx->lox', addr, target.dpt, value);
    recordLive('knx', addr, value);
    sendToLoxone(target.uuid, value);
  });

  // ── Loxone via node-lox-ws-api (identisch zu MiraiPanel) ───
  const LoxoneAPI = require('node-lox-ws-api');
  const loxApi = new LoxoneAPI(
    `${loxConn.host}:${loxConn.port || 80}`,
    loxConn.user,
    loxConn.pass,
    true,        // auto-reconnect
    'Token-Enc', // RSA+AES-verschlüsselte Token-Auth (Firmware 9.x+)
    30000
  );
  // node-lox-ws-api setzt _reconnect_time nie -> setTimeout(..., undefined) =
  // 0 ms, also Dauerschleife ohne Pause, solange der Miniserver neu startet
  // (2026-12-30: ~1700 Zeilen in bridge.log). Gleiche Loesung wie MiraiPanel.
  loxApi._reconnect_time = 5000;

  // Punkt 1: Initial-Dump nach jeder Authentifizierung nicht blind auf den
  // Bus schreiben. Gemerkte Werte vom letzten Bridge-Lauf laden.
  const loxFilter = new LoxChangeFilter();
  try {
    loxFilter.load(JSON.parse(fs.readFileSync(PATHS.loxValues, 'utf8')));
    console.log('[lox] Letzte Ausgangswerte vom vorherigen Bridge-Lauf geladen');
  } catch (e) {
    if (e.code !== 'ENOENT') console.warn('[lox] Konnte gemerkte Ausgangswerte nicht laden:', e.message);
  }
  let loxValuesSaveTimer = null;
  function scheduleLoxValuesSave() {
    if (loxValuesSaveTimer) return;
    loxValuesSaveTimer = setTimeout(() => {
      loxValuesSaveTimer = null;
      try { fs.writeFileSync(PATHS.loxValues, JSON.stringify(loxFilter.snapshot())); }
      catch (e) { console.warn('[lox] Konnte Ausgangswerte nicht speichern:', e.message); }
    }, 1000);
  }

  let loxAuthorized = false;
  // Angemeldet heisst noch nicht, dass Zustaende kommen: die Lib holt erst
  // LoxAPPversion3 und LoxAPP3.json und schaltet danach EINMAL die
  // Zustandsmeldungen ein (enablebinstatusupdate). Bleibt eine Antwort aus
  // (Miniserver startet nach dem Speichern noch), wiederholt sie das nicht -
  // die Bridge war dann angemeldet, bekam aber nie wieder einen Zustand
  // (2026-12-30 nach Speichern in den V2). Bleiben nach der Anmeldung
  // LOX_STATE_TIMEOUT_MS lang alle Zustaende aus, wird neu verbunden.
  const LOX_STATE_TIMEOUT_MS = 60000;
  let loxStates = false;
  let stateWatchdog = null;
  loxApi.on('authorized',       () => {
    loxAuthorized = true;
    loxStates = false;
    clearTimeout(stateWatchdog);
    stateWatchdog = setTimeout(() => {
      if (loxAuthorized && !loxStates) {
        console.error('[lox] Angemeldet, aber keine Zustaende vom Miniserver - Verbindung wird neu aufgebaut');
        // close() schliesst den WebSocket, dessen close-Ereignis loest in
        // der Lib reconnect() aus (nach _reconnect_time).
        loxApi.close();
      }
    }, LOX_STATE_TIMEOUT_MS);
    loxFilter.newConnection();
    readAllInputs('Loxone verbunden');
    console.log('[lox] Authentifiziert ✓ (Initial-Dump wird nur bei Aenderung bzw. send_on_connect weitergegeben)');
  });
  loxApi.on('auth_failed',      () => { loxAuthorized = false; console.error('[lox] Authentifizierung fehlgeschlagen'); });
  loxApi.on('connect_failed',   () => { loxAuthorized = false; console.error('[lox] Verbindung fehlgeschlagen'); });
  loxApi.on('connection_error', (e) => console.error('[lox] Fehler:', e && e.message || e));
  loxApi.on('close',            () => { loxAuthorized = false; loxStates = false; clearTimeout(stateWatchdog); console.warn('[lox] Verbindung getrennt'); });
  // close() ohne bestehenden WebSocket meldet nur close_failed und baut NICHT
  // neu auf - dann den Neuaufbau direkt anstossen.
  loxApi.on('close_failed',     () => { console.warn('[lox] Schliessen nicht moeglich (keine Verbindung) - baue neu auf'); loxApi.reconnect(); });
  loxApi.on('reconnect',        () => console.log('[lox] Reconnect…'));

  const pendingCommands = new Map();
  const LOX_UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{16}$/i;

  function sendToLoxone(uuid, value) {
    const key = uuid.toLowerCase();
    if (!LOX_UUID_RE.test(key)) {
      console.warn(`[cmd] Ziel sieht nicht wie eine echte Loxone-UUID aus, übersprungen: "${key}" = ${value}`);
      return;
    }
    if (!loxAuthorized) {
      console.warn(`[cmd] Noch nicht bei Loxone authentifiziert — Befehl trotzdem versucht: ${key} = ${value}`);
    }
    if (typeof loxApi.is_connected === 'function' && !loxApi.is_connected()) {
      console.error(`[cmd] Keine Loxone-Verbindung — Befehl verworfen: ${key} = ${value}`);
      return;
    }
    // URL-kodiert: Texte (DPT 16) koennen Leerzeichen, "/" oder Umlaute
    // enthalten, die den Befehlspfad sonst zerbrechen. Zahlen bleiben gleich.
    const cmd = `jdev/sps/io/${key}/${encodeURIComponent(String(value))}`;
    if (logLevel.enabled(logLevel.DEBUG)) console.log(`[cmd] ${cmd}`);
    try {
      pendingCommands.set(key, Date.now());
      loxApi.send_command(cmd);
      recordLive('cmd', key, value);
    } catch (e) {
      pendingCommands.delete(key);
      console.error(`[cmd] send_command fehlgeschlagen für ${key}:`, e && e.message || e);
    }
  }

  // Loxone-Zustand -> KNX-Bus. NICHT retained (Schreibbefehl, kein
  // persistenter Zustand — anders als MiraiPanels publishState()).
  // "/write-bytes" (nicht "/write", das laut knx-mqtt-Doku einen
  // string-formatierten Wert statt Rohbytes erwartet) mit dem rohen
  // KNX-Byte-Buffer direkt als Payload — konsistent mit
  // outgoingMqttMessage.type=bytes auf der Lese-Seite (siehe config.yaml.default).
  function publishToKnx(addr, dpt, value, source = 'lox->knx') {
    if (!mqttClient.connected) { console.error(`[knx] Keine MQTT-Verbindung — Schreibbefehl für ${addr} verworfen`); return; }
    // encodeWire: "/write-bytes" erwartet das Leitungsformat von knx-go (bei
    // DPTs > 6 Bit mit fuehrendem 0x00), siehe dptCodec.js.
    const buf = dptCodec.encodeWire(dpt, value);
    if (buf === null) {
      console.warn(`[knx] ${addr}: Wert "${value}" ist kein gueltiger DPT-${dpt}-Wert, nicht gesendet`);
      return;
    }
    if (echoGuard.isEcho(addr, buf)) {
      if (logLevel.enabled(logLevel.DEBUG)) console.log(`[knx] ${addr} <- ${value}: Echo des gerade empfangenen Bus-Werts, nicht gesendet`);
      return;
    }
    const topic = joinTopic(topicPrefix, addr) + '/write-bytes';
    mqttClient.publish(topic, buf, { qos: (knxCfg.mqtt && knxCfg.mqtt.qos) || 0, retain: false });
    ownWrites.noteBusValue(addr, buf);
    recordLive('knxout', addr, value);
    if (logLevel.enabled(logLevel.DEBUG)) console.log(`[knx] ${topic} <- ${value} (dpt ${dpt})`);
    recordActivity(source, addr, dpt, value);
  }

  function handleLoxUpdate(uuid, value) {
    loxStates = true; // Zustandsmeldungen laufen (siehe stateWatchdog)
    const key = uuid.toLowerCase();
    const sentAt = pendingCommands.get(key);
    if (sentAt !== undefined) {
      pendingCommands.delete(key);
      if (logLevel.enabled(logLevel.DEBUG)) console.log(`[latenz] ${key}: ${Date.now() - sentAt}ms (MQTT-Befehl -> Loxone-Rückmeldung)`);
    }
    const target = outputMap.get(key);
    if (!target) return;
    recordLive('lox', key, value);
    lastOut.set(target.addr, value);
    const send = loxFilter.shouldSend(key, value, target.sendOnConnect);
    scheduleLoxValuesSave();
    if (!send) {
      if (logLevel.enabled(logLevel.DEBUG)) console.log(`[knx] ${target.addr} <- ${value}: unveraendert/Initialwert, nicht gesendet`);
      return;
    }
    publishToKnx(target.addr, target.dpt, value);
  }

  loxApi.on('update_event_value', (uuid, value) => handleLoxUpdate(uuid, value));
  loxApi.on('update_event_text',  (uuid, text)  => handleLoxUpdate(uuid, text));

  // ── Punkt 3: zyklisches Senden Loxone -> KNX ─────────────────────────────
  // Zeilenfeld cyclic (Sekunden, min. 10): letzten bekannten Wert periodisch
  // erneut senden (Ersatz fuer Loxones Cyclic=60, z.B. Aussentemperatur fuer
  // KNX-Raumregler). Solange noch kein Wert bekannt ist, wird nichts gesendet.
  const cyclicByAddr = new Map();
  for (const row of gaRows) {
    if (!row || !row.addr) continue;
    const sec = toInterval(row.cyclic, 10);
    if (sec && sec > (cyclicByAddr.get(row.addr) || 0)) cyclicByAddr.set(row.addr, sec);
  }
  for (const [addr, sec] of cyclicByAddr) {
    const dpt = gaDpt.get(addr);
    if (!dpt) { console.warn(`[knx] ${addr}: cyclic gesetzt, aber kein DPT - zyklisches Senden aus`); continue; }
    setInterval(() => {
      if (!lastOut.has(addr)) return;
      publishToKnx(addr, dpt, lastOut.get(addr), 'zyklisch');
    }, sec * 1000);
    console.log(`[knx] ${addr}: zyklisches Senden alle ${sec} s`);
  }

  // ── KNX-Zeitgeber: periodischer Systemzeit-Push (DPT 10.001/11.001) ──────
  // Oeffentlicher KNX-Standard (nicht projektspezifisch geraten), siehe
  // dptCodec.encodeTimeOfDay()/encodeDate(). Leere Adresse(n) = deaktiviert,
  // kein Timer gestartet. Ziel: KNX-Uhren/Displays am Bus zeigen die
  // LoxBerry-Systemzeit an.
  const timeAddr = (cfg.time_addr || '').trim();
  const dateAddr = (cfg.date_addr || '').trim();
  if (timeAddr || dateAddr) {
    function publishSystemTime() {
      if (!mqttClient.connected) return;
      const now = new Date();
      if (timeAddr) {
        const tbuf = dptCodec.toWire('10.001', dptCodec.encodeTimeOfDay(now));
        mqttClient.publish(joinTopic(topicPrefix, timeAddr) + '/write-bytes', tbuf, { qos: 0, retain: false });
        ownWrites.noteBusValue(timeAddr, tbuf);
        recordActivity('zeitgeber', timeAddr, '10.001', now.toLocaleTimeString('de-DE'), 'Systemzeit');
      }
      if (dateAddr) {
        const dbuf = dptCodec.toWire('11.001', dptCodec.encodeDate(now));
        mqttClient.publish(joinTopic(topicPrefix, dateAddr) + '/write-bytes', dbuf, { qos: 0, retain: false });
        ownWrites.noteBusValue(dateAddr, dbuf);
        recordActivity('zeitgeber', dateAddr, '11.001', now.toLocaleDateString('de-DE'), 'Systemdatum');
      }
    }
    // Einmal sofort, danach synchron zur vollen Minute (Sekunde 0), damit
    // KNX-Geraete am Bus sich an LoxBerrys tatsaechlicher Sekunde orientieren.
    publishSystemTime();
    setTimeout(() => {
      publishSystemTime();
      setInterval(publishSystemTime, 60000);
    }, (60 - new Date().getSeconds()) * 1000);
    console.log(`[zeitgeber] aktiv (Uhrzeit=${timeAddr || '-'}, Datum=${dateAddr || '-'})`);
  }

  // ── Punkt 8: Heartbeat / Ausfallerkennung ────────────────────────────────
  // Alle heartbeat_interval Sekunden (Standard 30) wird der Gesamtzustand
  // geprueft und nach /dev/shm geschrieben (Status-Seite). Ist zusaetzlich
  // heartbeat_uuid gesetzt (virtueller Eingang), zaehlt die Bridge dort einen
  // Wert hoch - aber NUR solange alles ok ist. Bleibt der Zaehler stehen,
  // loest Loxones Watchdog-Logik aus. knx_timeout (Standard 300 s, 0 = aus):
  // so lange darf kein Telegramm vom Bus kommen, bevor KNX als ausgefallen
  // gilt - zuverlaessig nur mit Pruefadresse (heartbeat_probe_addr), weil
  // normaler Busverkehr von der Nutzung abhaengt.
  const hbUuid = String(cfg.heartbeat_uuid || '').trim().toLowerCase();
  const hbInterval = toInterval(cfg.heartbeat_interval === undefined ? 30 : cfg.heartbeat_interval, 5) || 30;
  const knxTimeoutSec = cfg.knx_timeout === undefined ? 300 : Math.max(0, Number(cfg.knx_timeout) || 0);
  let hbCounter = 0;
  let knxServiceState; // ActiveState; undefined = noch nicht abgefragt / nicht abfragbar
  let knxServiceSub = '';
  let knxServiceSince = null; // seit wann aktiv (ms)
  function pollKnxService() {
    execFile('systemctl', ['show', 'knxmqtt.service', '-p', 'ActiveState', '-p', 'SubState', '-p', 'ActiveEnterTimestamp'],
      { timeout: 5000 }, (err, stdout) => {
        if (err && err.code === 'ENOENT') { knxServiceState = undefined; return; } // ohne systemd (Entwicklung)
        const kv = {};
        for (const line of String(stdout || '').split('\n')) {
          const i = line.indexOf('=');
          if (i > 0) kv[line.slice(0, i)] = line.slice(i + 1).trim();
        }
        knxServiceState = kv.ActiveState || 'unbekannt';
        knxServiceSub = kv.SubState || '';
        knxServiceSince = knxServiceState === 'active' ? parseSystemdTime(kv.ActiveEnterTimestamp) : null;
      });
  }

  // ── KNX-Waechter: knx-mqtt ueberwachen und nur bei Bedarf (neu) starten ───
  // Vor jedem Start wird das Gateway direkt gefragt: antwortet es, und ist
  // ein Tunnel frei? Sonst wird gewartet (30 s, 1 min, 2 min, dann 5 min)
  // statt blind neu zu starten. systemd startet knx-mqtt nur noch als
  // Sicherheitsnetz (falls die Bridge selbst ausfaellt), mit 1-10 min Abstand.
  const gwEndpoint = (() => {
    const m = /^\s*([^:\s]+):(\d+)\s*$/.exec(String((knxCfg.knx && knxCfg.knx.endpoint) || ''));
    return m ? { host: m[1], port: Number(m[2]) } : null;
  })();
  const checkGateway = gwEndpoint && cfg.bus_mode !== 'knxd'; // bei knxd laeuft das "Gateway" lokal
  const supervisor = new KnxSupervisor();
  const supState = { endpoint: gwEndpoint ? `${gwEndpoint.host}:${gwEndpoint.port}` : null, gateway_checks: !!checkGateway, actions: [], next_attempt: null, tunnels: null };
  let supervising = false;
  function saveSupervisor() {
    try { fs.writeFileSync(PATHS.supervisor, JSON.stringify(supState)); }
    catch (e) { console.warn('[knx-waechter] Konnte Status nicht speichern:', e.message); }
  }
  function supAction(text, kind) {
    supState.actions.unshift({ ts: localTimestamp(), text, kind });
    if (supState.actions.length > 20) supState.actions.length = 20;
    (kind === 'warn' ? console.warn : console.log)(`[knx-waechter] ${text}`);
  }
  async function superviseKnx(now) {
    if (supervising) return;
    const reason = supervisor.need({ serviceState: knxServiceState, serviceSince: knxServiceSince, lastKnxRx, now, knxTimeoutSec });
    if (!reason) {
      if (supervisor.attempt) supAction('knx-mqtt laeuft wieder, KNX-Telegramme kommen an', 'ok');
      supervisor.reset();
      supState.next_attempt = null;
      saveSupervisor();
      return;
    }
    if (!supervisor.due(now)) return;
    supervising = true;
    try {
      let blocker = null;
      if (checkGateway) {
        const g = await knxgw.gatewayStatus(gwEndpoint.host, gwEndpoint.port, { full: false });
        supState.gateway = { ts: localTimestamp(), reachable: g.reachable, name: g.name || null, ia: g.ia || null, tunnel_free: !!g.tunnelFree };
        if (!g.reachable) blocker = `Gateway ${supState.endpoint} antwortet nicht`;
        else if (!g.tunnelFree) blocker = `Gateway lehnt Tunnel ab: ${g.tunnelRefusal || 'kein freier Tunnel'}`;
      }
      if (blocker) {
        const d = supervisor.schedule(now);
        supAction(`${reason} - knx-mqtt wird nicht gestartet: ${blocker}. Naechster Versuch in ${d} s`, 'warn');
      } else {
        const action = knxServiceState === 'active' ? 'restart' : 'start';
        await new Promise((resolve) => execFile('sudo', ['-n', 'systemctl', action, 'knxmqtt.service'], { timeout: 20000 }, (err) => {
          if (err) supAction(`systemctl ${action} knxmqtt fehlgeschlagen: ${err.message}`, 'warn');
          resolve();
        }));
        const d = supervisor.schedule(now);
        supAction(`${reason} - knx-mqtt ${action === 'start' ? 'gestartet' : 'neu gestartet'}` +
          `${checkGateway ? ' (Gateway erreichbar, Tunnel frei)' : ''}. Naechste Pruefung fruehestens in ${d} s`, 'warn');
      }
      supState.next_attempt = localTimestampOf(new Date(supervisor.nextAt));
    } catch (e) {
      console.warn('[knx-waechter] Fehler:', e.message);
    } finally {
      supervising = false;
      saveSupervisor();
    }
  }

  // Tunnelbelegung fuer die Status-Seite: beim Start und alle 15 min (oeffnet
  // die freien Tunnel nur fuer einen Augenblick und trennt sie sofort).
  async function refreshTunnels() {
    if (!checkGateway) return;
    try {
      const g = await knxgw.gatewayStatus(gwEndpoint.host, gwEndpoint.port, { full: true });
      supState.tunnels = {
        ts: localTimestamp(), reachable: g.reachable, name: g.name || null, ia: g.ia || null,
        configured: g.configured || null, free: g.free || [], used: g.used || null,
        factory_default: !!g.factoryDefault, error: g.error || null,
      };
      if (g.factoryDefault) console.warn('[knx-waechter] Alle Tunnel des Gateways haben dieselbe Adresse - nur EIN Tunnel nutzbar (Schnittstelle mit der ETS in Betrieb nehmen)');
      saveSupervisor();
    } catch (e) {
      console.warn('[knx-waechter] Tunnelstatus nicht lesbar:', e.message);
    }
  }
  setTimeout(refreshTunnels, 15000);
  setInterval(refreshTunnels, 15 * 60 * 1000);
  const incidents = new IncidentTracker(20);
  try {
    incidents.load(JSON.parse(fs.readFileSync(PATHS.incidents, 'utf8')), Date.now());
  } catch (e) {
    if (e.code !== 'ENOENT') console.warn('[heartbeat] Konnte Stoerungsprotokoll nicht laden:', e.message);
  }
  function saveIncidents() {
    try { fs.writeFileSync(PATHS.incidents, JSON.stringify(incidents.list)); }
    catch (e) { console.warn('[heartbeat] Konnte Stoerungsprotokoll nicht speichern:', e.message); }
  }
  const hhmmss = (ms) => localTimestampOf(new Date(ms)).slice(11);

  function heartbeatTick() {
    pollKnxService();
    const health = assessHealth({
      mqtt: mqttClient.connected,
      lox: loxAuthorized,
      loxStates,
      knxService: knxServiceState,
      lastKnxRx,
      now: Date.now(),
      knxTimeoutSec,
    });
    if (health.ok && hbUuid) {
      hbCounter = hbCounter >= 99999 ? 1 : hbCounter + 1;
      sendToLoxone(hbUuid, hbCounter);
    }
    // Beginn, neue Gruende und Ende einer Stoerung je EINE Zeile (statt wie
    // bisher alle 30 s dieselbe), mit dem Zustand zum Zeitpunkt des Beginns.
    const ev = incidents.update(health, Date.now(), {
      mqtt: mqttClient.connected,
      lox: loxAuthorized,
      lox_states: loxStates,
      knx_service: knxServiceState || null,
      last_knx_rx: lastKnxRx ? localTimestampOf(new Date(lastKnxRx)) : null,
      last_knx_addr: lastKnxAddr || null,
    });
    if (ev && ev.type === 'start') {
      const d = ev.incident.detail;
      console.warn(`[heartbeat] STOERUNG: ${health.reasons.join(', ')} | letztes KNX-Telegramm ${d.last_knx_rx || 'keines'}` +
        `${d.last_knx_addr ? ' von ' + d.last_knx_addr : ''}, MQTT ${d.mqtt ? 'ok' : 'getrennt'}, Loxone ${d.lox ? (d.lox_states ? 'ok' : 'ohne Zustaende') : 'getrennt'}, knx-mqtt ${d.knx_service || '?'}`);
    } else if (ev && ev.type === 'change') {
      console.warn(`[heartbeat] Stoerung, zusaetzlich: ${ev.added.join(', ')}`);
    } else if (ev && ev.type === 'end') {
      const i = ev.incident;
      console.log(`[heartbeat] wieder ok nach ${Math.round((i.end - i.start) / 1000)} s (Stoerung seit ${hhmmss(i.start)}: ${i.reasons.join(', ')})`);
    }
    if (ev) saveIncidents();
    superviseKnx(Date.now());
    // Erst bewerten, dann die naechste Pruef-Leseanfrage stellen: jeder Tick
    // beurteilt die Antwort auf die Anfrage des vorherigen Ticks.
    if (probeAddr) readQueue.enqueue(probeAddr);
    try {
      fs.writeFileSync(PATHS.health, JSON.stringify({
        ts: localTimestamp(),
        ok: health.ok,
        reasons: health.reasons,
        mqtt: mqttClient.connected,
        lox: loxAuthorized,
        lox_states: loxStates,
        knx_service: knxServiceState || null,
        knx_service_sub: knxServiceSub || null,
        last_knx_rx: lastKnxRx ? localTimestampOf(new Date(lastKnxRx)) : null,
        last_knx_addr: lastKnxAddr || null,
        knx_timeout: knxTimeoutSec,
        probe_addr: probeAddr || null,
        incidents: incidents.list.map(i => ({
          start: localTimestampOf(new Date(i.start)),
          end: i.end != null ? localTimestampOf(new Date(i.end)) : null,
          duration_s: i.end != null ? Math.round((i.end - i.start) / 1000) : Math.round((Date.now() - i.start) / 1000),
          reasons: i.reasons,
          ended_by: i.endedBy || null,
          detail: i.detail || {},
        })),
        heartbeat_uuid: hbUuid || null,
        heartbeat_counter: hbCounter,
      }));
    } catch (e) {
      console.warn('[heartbeat] Konnte health.json nicht schreiben:', e.message);
    }
  }
  pollKnxService();
  setInterval(heartbeatTick, hbInterval * 1000);
  console.log(`[heartbeat] Pruefung alle ${hbInterval} s, KNX-Timeout ${knxTimeoutSec || 'aus'}, ` +
    `Pruefadresse ${probeAddr || '-'}` +
    (hbUuid ? `, Zaehler -> ${hbUuid}` : ' (kein heartbeat_uuid)'));

  console.log(`[lox] Verbinde mit ${loxConn.host}:${loxConn.port || 80}…`);
  loxApi.connect();
}

main().catch(e => {
  console.error('[bridge] Fataler Fehler:', e);
  process.exit(1);
});
