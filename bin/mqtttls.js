'use strict';
// MQTT über TLS für KNXtoLOX - gleiches Konzept wie MiraiBase, abfallio,
// froniusmqtt und EaseeMQTT (Logik aus abfallio src-ts/lib/mqtt-tls.ts
// übernommen): Zertifikat wird in der Web-UI hochgeladen (kein Terminal),
// hier geprüft und als PEM abgelegt; ein Verbindungstest meldet Fehler als
// Art ("kind"), die die Web-UI in verständliche Sätze übersetzt.
// Zertifikate werden immer geprüft (rejectUnauthorized), mindestens TLS 1.2.
//
// Einstellungen in bridge.json: mqtt_tls (bool), mqtt_tls_port (Standard
// 8883), mqtt_tls_host (optional). Host und Zugangsdaten kommen sonst wie
// bisher aus LoxBerrys general.json. mqtt_tls_host ersetzt den Host, wenn das
// Broker-Zertifikat auf eine andere Adresse/einen anderen Namen ausgestellt
// ist (z.B. general.json "localhost", Zertifikat auf die LAN-IP): knx-mqtt
// kann keinen abweichenden Servernamen prüfen, deshalb verbinden sich beide
// Dienste direkt mit dieser Adresse.
//
// Kommandozeile (von api.cgi aufgerufen, Ausgabe JSON):
//   node mqtttls.js ca-import <hochgeladene Datei> <Ziel> [Broker-Host]
//   node mqtttls.js ca-info <Datei>
//   node mqtttls.js mqtt-test <Config-Ordner>

const fs = require('fs');
const net = require('net');
const path = require('path');
const { X509Certificate } = require('crypto');

const CA_FILE_NAME = 'mqtt-ca.pem';
const MAX_CERT_BYTES = 64 * 1024;
const TEST_TIMEOUT_MS = 8000;

/** PEM-Blöcke oder ein einzelnes DER-Zertifikat; wirft not_a_certificate. */
function parseCertificates(buf) {
  const text = buf.toString('latin1');
  const blocks = text.match(/-----BEGIN CERTIFICATE-----[\s\S]+?-----END CERTIFICATE-----/g);
  try {
    if (blocks && blocks.length > 0) return blocks.map((b) => new X509Certificate(b));
    return [new X509Certificate(buf)];
  } catch (e) {
    throw new Error('not_a_certificate');
  }
}

function cn(dn) {
  const m = /(?:^|\n)CN=([^\n]+)/.exec(dn || '');
  return m ? m[1].trim() : String(dn || '').replace(/\n/g, ', ');
}

/** DNS-Namen und IPs aus subjectAltName, sonst der CN. */
function certificateNames(cert) {
  const names = String(cert.subjectAltName || '')
    .split(/,\s*/)
    .map((e) => e.replace(/^(DNS|IP Address):/i, '').trim())
    .filter(Boolean);
  if (names.length === 0) {
    const c = cn(cert.subject);
    if (c) names.push(c);
  }
  return [...new Set(names)];
}

function describe(certs, now = new Date()) {
  const c = certs[0];
  return {
    subject: cn(c.subject),
    issuer: cn(c.issuer),
    self_signed: c.subject === c.issuer && c.checkIssued(c),
    is_ca: !!c.ca,
    names: certificateNames(c),
    valid_from: new Date(c.validFrom).toISOString().slice(0, 10),
    valid_to: new Date(c.validTo).toISOString().slice(0, 10),
    expired: new Date(c.validTo).getTime() < now.getTime(),
    count: certs.length,
    fingerprint: c.fingerprint256,
  };
}

function hostMatches(host, names) {
  const h = String(host || '').trim().toLowerCase();
  return names.some((n) => {
    const name = n.toLowerCase();
    if (name === h) return true;
    if (name.startsWith('*.') && !net.isIP(h)) return h.slice(h.indexOf('.') + 1) === name.slice(2);
    return false;
  });
}

/**
 * Adresse, die statt des Hosts eingetragen werden sollte, wenn der Host nicht
 * im (Broker-)Zertifikat steht: hier auch IPs (siehe Kopfkommentar - es wird
 * direkt mit dieser Adresse verbunden). Leer = nichts einzutragen.
 */
function suggestHost(host, names) {
  if (!host || hostMatches(host, names)) return '';
  return names.find((n) => !n.startsWith('*.') && !/\s/.test(n)) || '';
}

function presentedNames(err) {
  const e = err || {};
  const san = (e.cert && e.cert.subjectaltname) || ((/altnames:\s*(.+)$/i.exec(String(e.message || '')) || [])[1]) || '';
  const names = san.split(/,\s*/).map((x) => x.replace(/^(DNS|IP Address):/i, '').trim()).filter(Boolean);
  if (names.length === 0 && e.cert && e.cert.subject && e.cert.subject.CN) names.push(e.cert.subject.CN);
  return names;
}

function importCa(src, dest) {
  if (fs.statSync(src).size > MAX_CERT_BYTES) throw new Error('too_large');
  const certs = parseCertificates(fs.readFileSync(src));
  const tmp = dest + '.tmp';
  fs.writeFileSync(tmp, certs.map((c) => c.toString().trim()).join('\n') + '\n', { mode: 0o644 });
  fs.renameSync(tmp, dest);
  return describe(certs);
}

function caInfo(file) {
  try {
    return describe(parseCertificates(fs.readFileSync(file)));
  } catch (e) {
    return null;
  }
}

function classify(err, tls) {
  const e = err || {};
  const code = String(e.code == null ? '' : e.code);
  const msg = String(e.message || err || '');
  if (/TLS CA file/i.test(msg)) return 'ca_file';
  if (code === 'ERR_TLS_CERT_ALTNAME_INVALID' || /altnames|does not match certificate/i.test(msg)) return 'tls_name';
  if (code === 'CERT_HAS_EXPIRED' || code === 'CERT_NOT_YET_VALID') return 'tls_expired';
  if (['DEPTH_ZERO_SELF_SIGNED_CERT', 'SELF_SIGNED_CERT_IN_CHAIN', 'UNABLE_TO_VERIFY_LEAF_SIGNATURE',
    'UNABLE_TO_GET_ISSUER_CERT_LOCALLY', 'UNABLE_TO_GET_ISSUER_CERT', 'CERT_UNTRUSTED'].includes(code)) return 'tls_untrusted';
  if (code === 'ERR_SSL_WRONG_VERSION_NUMBER' || /wrong version number|EPROTO|packet length too long/i.test(code + msg)) return 'tls_on_plain_port';
  if (['4', '5', '134', '135'].includes(code) || /bad user ?name or password|not authori[sz]ed/i.test(msg)) return 'auth';
  if (code === 'ECONNREFUSED') return 'refused';
  if (['ENOTFOUND', 'EHOSTUNREACH', 'ENETUNREACH', 'EAI_AGAIN'].includes(code)) return 'unreachable';
  if (code === 'ETIMEDOUT' || /timeout/i.test(msg)) return 'timeout';
  if (/ECONNRESET|socket hang up|connection closed/i.test(code + msg)) return tls ? 'other' : 'plain_on_tls_port';
  return 'other';
}

/** Ziel der MQTT-Verbindung aus bridge.json + general.json-Zugang. */
function brokerTarget(cfg, conn) {
  const tls = !!(cfg && cfg.mqtt_tls === true);
  const override = tls ? String((cfg && cfg.mqtt_tls_host) || '').trim() : '';
  const port = tls ? (parseInt(cfg.mqtt_tls_port, 10) || 8883) : conn.port;
  const host = override || conn.host;
  const hp = net.isIPv6(host) ? `[${host}]` : host;
  return { tls, host, port, broker: `${tls ? 'mqtts' : 'mqtt'}://${hp}:${port}` };
}

/** Optionen für mqtt.connect(); wirft bei unlesbarer CA-Datei ("TLS CA file ..."). */
function connectOptions(cfgDir, target) {
  if (!target.tls) return { protocol: 'mqtt', host: target.host, port: target.port };
  const opts = { protocol: 'mqtts', host: target.host, port: target.port, rejectUnauthorized: true, minVersion: 'TLSv1.2' };
  const caFile = path.join(cfgDir, CA_FILE_NAME);
  if (fs.existsSync(caFile)) {
    try {
      opts.ca = fs.readFileSync(caFile);
    } catch (e) {
      throw new Error(`TLS CA file ${caFile} nicht lesbar: ${e.message}`);
    }
  }
  return opts;
}

function readGeneralMqtt() {
  const home = process.env.LBHOMEDIR || '/opt/loxberry';
  const g = JSON.parse(fs.readFileSync(path.join(home, 'config', 'system', 'general.json'), 'utf8'));
  const m = g.Mqtt;
  if (!m || !m.Brokerhost) throw new Error('MQTT Gateway ist in LoxBerry nicht konfiguriert');
  return { host: m.Brokerhost, port: parseInt(m.Brokerport, 10) || 1883, user: m.Brokeruser || undefined, pass: m.Brokerpass || undefined };
}

/** Einmal mit den gespeicherten Einstellungen verbinden und trennen (es wird nichts publiziert). */
function mqttTest(cfgDir) {
  return new Promise((resolve) => {
    let target = { tls: false, broker: '' };
    let done = false;
    let client = null;
    const finish = (res) => {
      if (done) return;
      done = true;
      if (client) { try { client.end(true); } catch (e) { /* egal */ } }
      resolve(res);
    };
    try {
      const cfg = JSON.parse(fs.readFileSync(path.join(cfgDir, 'bridge.json'), 'utf8'));
      const conn = readGeneralMqtt();
      target = brokerTarget(cfg, conn);
      const mqtt = require('mqtt');
      client = mqtt.connect({
        ...connectOptions(cfgDir, target),
        username: conn.user, password: conn.pass,
        clientId: 'knxlox_test_' + Math.random().toString(16).slice(2, 8),
        reconnectPeriod: 0, connectTimeout: TEST_TIMEOUT_MS,
      });
    } catch (err) {
      finish({ ok: false, broker: target.broker, tls: target.tls, kind: classify(err, target.tls), message: String(err.message || err).slice(0, 300) });
      return;
    }
    const timer = setTimeout(() => finish({ ok: false, broker: target.broker, tls: target.tls, kind: 'timeout', message: 'timeout' }), TEST_TIMEOUT_MS + 2000);
    client.on('connect', () => { clearTimeout(timer); finish({ ok: true, broker: target.broker, tls: target.tls }); });
    client.on('error', (err) => {
      clearTimeout(timer);
      const kind = classify(err, target.tls);
      const res = { ok: false, broker: target.broker, tls: target.tls, kind, message: String(err.message || err).slice(0, 300) };
      if (kind === 'tls_name') {
        const s = suggestHost(target.host, presentedNames(err));
        if (s) res.suggested_host = s;
      }
      finish(res);
    });
    client.on('close', () => { clearTimeout(timer); finish({ ok: false, broker: target.broker, tls: target.tls, kind: target.tls ? 'other' : 'plain_on_tls_port', message: 'Verbindung vom Broker geschlossen' }); });
  });
}

module.exports = { CA_FILE_NAME, parseCertificates, certificateNames, describe, hostMatches, suggestHost, importCa, caInfo, classify, brokerTarget, connectOptions };

if (require.main === module) {
  const [cmd, a, b, c] = process.argv.slice(2);
  const print = (v) => process.stdout.write(JSON.stringify(v) + '\n');
  if (cmd === 'ca-import' && a && b) {
    try {
      const info = importCa(a, b);
      // Namen einer CA benennen die Ausstellerin, nicht den Broker.
      print({ success: true, path: b, info, suggested_host: info.is_ca ? '' : suggestHost(c || '', info.names) });
    } catch (e) {
      const code = ['too_large', 'not_a_certificate'].includes(e.message) ? e.message : 'write_failed';
      print({ success: false, code });
    }
  } else if (cmd === 'ca-info' && a) {
    print({ path: a, info: caInfo(a) });
  } else if (cmd === 'mqtt-test' && a) {
    mqttTest(a).then((r) => { print(r); process.exit(0); });
  } else {
    print({ error: 'usage: mqtttls.js ca-import <src> <dest> [host] | ca-info <file> | mqtt-test <cfgdir>' });
    process.exit(2);
  }
}
