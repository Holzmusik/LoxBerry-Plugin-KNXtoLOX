'use strict';

// Direkter Draht zum KNXnet/IP-Gateway (z.B. Gira KNX IP-Schnittstelle),
// unabhaengig von knx-mqtt - fuer den KNX-Waechter der Bridge und die Anzeige
// der Tunnelbelegung auf der Status-Seite. Nur kurze, in sich geschlossene
// Vorgaenge: Geraetebeschreibung lesen, Tunnel oeffnen und sofort wieder
// trennen, Tunneladressen ueber die Geraeteverwaltung lesen. Nichts davon
// bleibt offen oder greift in den Tunnel von knx-mqtt ein.
//
// Kommandozeile (fuer api.cgi):  node knxgw.js status <host> [port]
//   -> JSON wie gatewayStatus() auf stdout
//
// Hintergrund (2027-01-01): Die Gira 2168 00 hat 4 Tunnelplaetze, im
// Auslieferungszustand aber alle mit derselben Adresse 15.15.255 - dann ist
// nur EIN Tunnel nutzbar. knx-mqtt meldet die Absage (E_NO_MORE_CONNECTIONS)
// nur als "response timeout", beendete sich und wurde von systemd alle 5 s
// neu gestartet; jeder Versuch konnte einen verwaisten Tunnel hinterlassen.

const dgram = require('dgram');

const SVC = {
  DESCRIPTION_REQUEST: 0x0203, DESCRIPTION_RESPONSE: 0x0204,
  CONNECT_REQUEST: 0x0205, CONNECT_RESPONSE: 0x0206,
  DISCONNECT_REQUEST: 0x0209, DISCONNECT_RESPONSE: 0x020a,
  DEVICE_CONFIGURATION_REQUEST: 0x0310, DEVICE_CONFIGURATION_ACK: 0x0311,
};

const STATUS_TEXT = {
  0x00: 'ok',
  0x22: 'Verbindungstyp nicht unterstuetzt (E_CONNECTION_TYPE)',
  0x23: 'Verbindungsoption nicht unterstuetzt (E_CONNECTION_OPTION)',
  0x24: 'kein freier Tunnel (E_NO_MORE_CONNECTIONS)',
  0x29: 'Tunnel-Schicht nicht unterstuetzt (E_TUNNELLING_LAYER)',
};

// HPAI mit 0.0.0.0:0 = "antworte an die Absenderadresse" (NAT-tauglich)
const HPAI_NAT = Buffer.from([8, 1, 0, 0, 0, 0, 0, 0]);
const CRI_TUNNEL = Buffer.from([4, 4, 2, 0]);  // Tunnel, Link-Layer
const CRI_DEVMGMT = Buffer.from([2, 3]);       // Geraeteverwaltung

function frame(svc, body) {
  const h = Buffer.alloc(6);
  h[0] = 6; h[1] = 0x10;
  h.writeUInt16BE(svc, 2);
  h.writeUInt16BE(6 + body.length, 4);
  return Buffer.concat([h, body]);
}

const iaStr = (hi, lo) => `${hi >> 4}.${hi & 15}.${lo}`;

// Eine UDP-"Sitzung" mit Empfangspuffer: wait(filter) liefert das erste
// passende Paket (auch wenn es schon vor dem Aufruf ankam).
class Session {
  constructor(host, port, timeoutMs) {
    this.host = host; this.port = port; this.timeoutMs = timeoutMs;
    this.sock = dgram.createSocket('udp4');
    this.inbox = [];
    this.waiters = [];
    this.sock.on('message', (msg) => {
      if (msg.length < 6 || msg[0] !== 6 || msg[1] !== 0x10) return;
      const pkt = { svc: msg.readUInt16BE(2), body: msg.subarray(6), raw: msg };
      const i = this.waiters.findIndex(w => w.filter(pkt));
      if (i >= 0) { const w = this.waiters.splice(i, 1)[0]; clearTimeout(w.timer); w.resolve(pkt); }
      else this.inbox.push(pkt);
    });
    this.sock.on('error', () => {});
  }
  open() {
    return new Promise((resolve, reject) => {
      this.sock.once('error', reject);
      this.sock.bind(0, () => { this.sock.removeListener('error', reject); resolve(); });
    });
  }
  send(svc, body) {
    return new Promise((resolve, reject) =>
      this.sock.send(frame(svc, body), this.port, this.host, err => (err ? reject(err) : resolve())));
  }
  wait(filter, timeoutMs = this.timeoutMs) {
    const i = this.inbox.findIndex(filter);
    if (i >= 0) return Promise.resolve(this.inbox.splice(i, 1)[0]);
    return new Promise((resolve) => {
      const w = { filter, resolve, timer: setTimeout(() => { this.waiters.splice(this.waiters.indexOf(w), 1); resolve(null); }, timeoutMs) };
      this.waiters.push(w);
    });
  }
  close() { try { this.sock.close(); } catch (e) { /* schon zu */ } }
}

async function withSession(host, port, timeoutMs, fn) {
  const s = new Session(host, port, timeoutMs);
  await s.open();
  try { return await fn(s); } finally { s.close(); }
}

// ── Geraetebeschreibung ──────────────────────────────────────────────────────
function parseDescription(body) {
  const dib = body;
  const out = {
    name: dib.subarray(24, 54).toString('latin1').replace(/\0.*$/s, ''),
    ia: iaStr(dib[4], dib[5]),
    programmingMode: !!(dib[3] & 1),
    serial: dib.subarray(8, 14).toString('hex'),
    services: [],
  };
  let i = dib[0];
  while (i + 2 <= dib.length && dib[i] > 0) {
    if (dib[i + 1] === 2) {
      for (let j = i + 2; j + 1 < i + dib[i]; j += 2) out.services.push({ family: dib[j], version: dib[j + 1] });
    }
    i += dib[i];
  }
  return out;
}

async function describe(host, port = 3671, timeoutMs = 2000) {
  return withSession(host, port, timeoutMs, async (s) => {
    await s.send(SVC.DESCRIPTION_REQUEST, HPAI_NAT);
    const p = await s.wait(x => x.svc === SVC.DESCRIPTION_RESPONSE);
    return p ? parseDescription(p.body) : null;
  });
}

// ── Verbindungen ─────────────────────────────────────────────────────────────
async function connect(s, cri) {
  await s.send(SVC.CONNECT_REQUEST, Buffer.concat([HPAI_NAT, HPAI_NAT, cri]));
  const p = await s.wait(x => x.svc === SVC.CONNECT_RESPONSE);
  if (!p) return { ok: false, status: null, statusText: 'keine Antwort' };
  const status = p.body[1];
  const res = { ok: status === 0, status, statusText: STATUS_TEXT[status] || `Status 0x${status.toString(16)}`, channel: p.body[0] };
  if (status === 0 && p.body.length >= 14 && p.body[10] === 4 && p.body[11] === 4) res.addr = iaStr(p.body[12], p.body[13]);
  return res;
}

async function disconnect(s, channel) {
  await s.send(SVC.DISCONNECT_REQUEST, Buffer.concat([Buffer.from([channel, 0]), HPAI_NAT]));
  return !!(await s.wait(x => x.svc === SVC.DISCONNECT_RESPONSE, 1500));
}

// Oeffnet nacheinander Tunnel, bis das Gateway ablehnt (max. `max`), und
// trennt danach alle wieder. Ergebnis: Adressen der freien Tunnel.
async function probeFreeTunnels(host, port = 3671, max = 8, timeoutMs = 2000) {
  const sessions = [];
  const free = [];
  let refusal = null;
  try {
    for (let n = 0; n < max; n++) {
      const s = new Session(host, port, timeoutMs);
      await s.open();
      const c = await connect(s, CRI_TUNNEL);
      if (!c.ok) { s.close(); refusal = c; break; }
      sessions.push({ s, channel: c.channel });
      free.push(c.addr || '?');
    }
  } finally {
    for (const { s, channel } of sessions) { await disconnect(s, channel).catch(() => {}); s.close(); }
  }
  return { free, refusal };
}

// ── Geraeteverwaltung: Eigenschaften lesen ───────────────────────────────────
async function readProperty(s, channel, seqRef, iot, pid, start, count = 1) {
  const cemi = Buffer.alloc(7);
  cemi[0] = 0xfc; cemi.writeUInt16BE(iot, 1); cemi[3] = 1; cemi[4] = pid;
  cemi.writeUInt16BE((count << 12) | start, 5);
  const seq = seqRef.seq; seqRef.seq = (seqRef.seq + 1) & 0xff;
  await s.send(SVC.DEVICE_CONFIGURATION_REQUEST, Buffer.concat([Buffer.from([4, channel, seq, 0]), cemi]));
  // body: [4, Kanal, Folge, 0, cEMI...] - cEMI ab body[4]: Code, IOT(2), Instanz, PID
  const p = await s.wait(x => x.svc === SVC.DEVICE_CONFIGURATION_REQUEST && x.body[4] === 0xfb && x.body[8] === pid);
  if (!p) return null;
  await s.send(SVC.DEVICE_CONFIGURATION_ACK, Buffer.from([4, channel, p.body[2], 0]));
  const c = p.body.subarray(4);
  if ((c[5] >> 4) === 0) return null; // Fehler/nicht vorhanden
  return c.subarray(7);
}

// Zusaetzliche physikalische Adressen = Tunneladressen
// (KNXnet/IP-Parameterobjekt, Typ 11, PID 53 ADDITIONAL_INDIVIDUAL_ADDRESSES)
async function readTunnelAddresses(host, port = 3671, timeoutMs = 2000) {
  return withSession(host, port, timeoutMs, async (s) => {
    const c = await connect(s, CRI_DEVMGMT);
    if (!c.ok) return null;
    const seqRef = { seq: 0 };
    try {
      const n = await readProperty(s, c.channel, seqRef, 11, 53, 0);
      if (!n) return null;
      const count = n.readUInt16BE(0);
      const out = [];
      for (let i = 1; i <= Math.min(count, 16); i++) {
        const e = await readProperty(s, c.channel, seqRef, 11, 53, i);
        out.push(e ? iaStr(e[0], e[1]) : '?');
      }
      return out;
    } finally {
      await disconnect(s, c.channel).catch(() => {});
    }
  });
}

// ── Gesamtstatus ─────────────────────────────────────────────────────────────
//   full=false: Beschreibung + EIN Tunneltest (fuer den Waechter, minimal)
//   full=true:  zusaetzlich Tunneladressen lesen und alle freien zaehlen
async function gatewayStatus(host, port = 3671, { full = true, timeoutMs = 2000 } = {}) {
  const res = { host, port, ts: Date.now(), reachable: false };
  try {
    const d = await describe(host, port, timeoutMs);
    if (!d) { res.error = 'Gateway antwortet nicht'; return res; }
    Object.assign(res, { reachable: true, name: d.name, ia: d.ia, programmingMode: d.programmingMode, serial: d.serial });
    if (!full) {
      const t = await withSession(host, port, timeoutMs, async (s) => {
        const c = await connect(s, CRI_TUNNEL);
        if (c.ok) await disconnect(s, c.channel).catch(() => {});
        return c;
      });
      res.tunnelFree = t.ok;
      if (!t.ok) res.tunnelRefusal = t.statusText;
      return res;
    }
    const configured = await readTunnelAddresses(host, port, timeoutMs).catch(() => null);
    const probe = await probeFreeTunnels(host, port, configured ? configured.length + 1 : 8, timeoutMs);
    res.configured = configured;
    res.free = probe.free;
    res.tunnelFree = probe.free.length > 0;
    if (probe.refusal && probe.refusal.status !== 0x24) res.tunnelRefusal = probe.refusal.statusText;
    if (configured) {
      const left = probe.free.slice();
      res.used = configured.filter((a) => { const i = left.indexOf(a); if (i >= 0) { left.splice(i, 1); return false; } return true; });
      res.factoryDefault = configured.length > 1 && configured.every(a => a === configured[0]);
    }
  } catch (e) {
    res.error = e.message;
  }
  return res;
}

module.exports = { describe, probeFreeTunnels, readTunnelAddresses, gatewayStatus, STATUS_TEXT };

if (require.main === module) {
  const [cmd, host, port] = process.argv.slice(2);
  if (cmd !== 'status' || !host) {
    console.error('Aufruf: node knxgw.js status <host> [port]');
    process.exit(2);
  }
  gatewayStatus(host, Number(port) || 3671, { full: true })
    .then(r => { process.stdout.write(JSON.stringify(r) + '\n'); process.exit(0); })
    .catch(e => { process.stdout.write(JSON.stringify({ error: e.message }) + '\n'); process.exit(1); });
}
