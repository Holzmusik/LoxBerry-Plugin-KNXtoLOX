'use strict';

// Tests fuer bin/knxgw.js gegen ein nachgebautes KNXnet/IP-Gateway (UDP auf
// localhost), das sich wie die Gira KNX IP-Schnittstelle 2168 00 verhaelt:
// Geraetebeschreibung, begrenzte Tunnelplaetze mit eigenen Adressen,
// Geraeteverwaltung mit PID 53 (Tunneladressen).

const test = require('node:test');
const assert = require('node:assert/strict');
const dgram = require('dgram');
const gw = require('../bin/knxgw');

function frame(svc, body) {
  const h = Buffer.alloc(6);
  h[0] = 6; h[1] = 0x10; h.writeUInt16BE(svc, 2); h.writeUInt16BE(6 + body.length, 4);
  return Buffer.concat([h, body]);
}
const ia = (s) => { const [a, l, d] = s.split('.').map(Number); return [(a << 4) | l, d]; };

// tunnels: Liste der Tunneladressen; busy: Anzahl schon belegter Plaetze
function fakeGateway({ tunnels, busy = 0, name = 'Gira KNX/IP-Schnittstelle', address = '1.1.101' }) {
  const sock = dgram.createSocket('udp4');
  const slots = tunnels.map((a, i) => ({ addr: a, used: i < busy, ch: null }));
  let nextCh = 30;
  const devmgmt = new Set();
  sock.on('message', (msg, rinfo) => {
    const svc = msg.readUInt16BE(2);
    const body = msg.subarray(6);
    const reply = (s, b) => sock.send(frame(s, b), rinfo.port, rinfo.address);
    if (svc === 0x0203) {
      const dib = Buffer.alloc(54);
      dib[0] = 54; dib[1] = 1; dib[2] = 0x02; dib[3] = 0;
      [dib[4], dib[5]] = ia(address);
      Buffer.from('00082d40a921', 'hex').copy(dib, 8);
      Buffer.from(name, 'latin1').copy(dib, 24);
      reply(0x0204, Buffer.concat([dib, Buffer.from([8, 2, 2, 1, 3, 1, 4, 1])]));
    } else if (svc === 0x0205) {
      const cri = body.subarray(16);
      if (cri[1] === 3) { const ch = nextCh++; devmgmt.add(ch); reply(0x0206, Buffer.concat([Buffer.from([ch, 0]), Buffer.alloc(8), Buffer.from([2, 3])])); return; }
      const slot = slots.find(s => !s.used);
      if (!slot) { reply(0x0206, Buffer.from([0, 0x24])); return; }
      slot.used = true; slot.ch = nextCh++;
      reply(0x0206, Buffer.concat([Buffer.from([slot.ch, 0]), Buffer.alloc(8), Buffer.from([4, 4, ...ia(slot.addr)])]));
    } else if (svc === 0x0209) {
      const ch = body[0];
      const slot = slots.find(s => s.ch === ch);
      if (slot) { slot.used = false; slot.ch = null; }
      devmgmt.delete(ch);
      reply(0x020a, Buffer.from([ch, 0]));
    } else if (svc === 0x0310) {
      const ch = body[1], seq = body[2], c = body.subarray(4);
      reply(0x0311, Buffer.from([4, ch, seq, 0]));
      const iot = c.readUInt16BE(1), pid = c[4], six = c.readUInt16BE(5) & 0xfff;
      let data;
      if (iot === 11 && pid === 53) data = six === 0 ? Buffer.from([0, tunnels.length]) : Buffer.from(ia(tunnels[six - 1]));
      const con = data
        ? Buffer.concat([Buffer.from([0xfb]), c.subarray(1, 5), Buffer.from([0x10 | (six >> 8), six & 0xff]), data])
        : Buffer.concat([Buffer.from([0xfb]), c.subarray(1, 5), Buffer.from([0x00 | (six >> 8), six & 0xff, 0x07])]);
      reply(0x0310, Buffer.concat([Buffer.from([4, ch, 0, 0]), con]));
    }
  });
  return new Promise(resolve => sock.bind(0, '127.0.0.1', () => resolve({ port: sock.address().port, slots, close: () => sock.close() })));
}

test('Geraetebeschreibung', async () => {
  const g = await fakeGateway({ tunnels: ['1.1.102'] });
  try {
    const d = await gw.describe('127.0.0.1', g.port);
    assert.equal(d.name, 'Gira KNX/IP-Schnittstelle');
    assert.equal(d.ia, '1.1.101');
    assert.equal(d.serial, '00082d40a921');
    assert.deepEqual(d.services.map(s => s.family), [2, 3, 4]);
  } finally { g.close(); }
});

test('Status: 4 Tunnel, einer belegt (knx-mqtt)', async () => {
  const g = await fakeGateway({ tunnels: ['1.1.102', '1.1.103', '1.1.104', '1.1.105'], busy: 1 });
  try {
    const s = await gw.gatewayStatus('127.0.0.1', g.port);
    assert.equal(s.reachable, true);
    assert.deepEqual(s.configured, ['1.1.102', '1.1.103', '1.1.104', '1.1.105']);
    assert.deepEqual(s.free, ['1.1.103', '1.1.104', '1.1.105']);
    assert.deepEqual(s.used, ['1.1.102']);
    assert.equal(s.factoryDefault, false);
    assert.equal(g.slots.filter(x => x.used).length, 1, 'Testtunnel wieder getrennt');
  } finally { g.close(); }
});

test('Status: Werkseinstellung 15.15.255, einziger Tunnel belegt', async () => {
  const g = await fakeGateway({ tunnels: ['15.15.255', '15.15.255', '15.15.255', '15.15.255'], busy: 4 });
  try {
    const s = await gw.gatewayStatus('127.0.0.1', g.port);
    assert.equal(s.factoryDefault, true);
    assert.equal(s.tunnelFree, false);
    assert.deepEqual(s.free, []);
  } finally { g.close(); }
});

test('Kurzpruefung fuer den Waechter: kein freier Tunnel', async () => {
  const g = await fakeGateway({ tunnels: ['1.1.102'], busy: 1 });
  try {
    const s = await gw.gatewayStatus('127.0.0.1', g.port, { full: false });
    assert.equal(s.reachable, true);
    assert.equal(s.tunnelFree, false);
    assert.match(s.tunnelRefusal, /E_NO_MORE_CONNECTIONS/);
  } finally { g.close(); }
});

test('Kurzpruefung: freier Tunnel, danach wieder getrennt', async () => {
  const g = await fakeGateway({ tunnels: ['1.1.102', '1.1.103'], busy: 1 });
  try {
    const s = await gw.gatewayStatus('127.0.0.1', g.port, { full: false });
    assert.equal(s.tunnelFree, true);
    assert.equal(g.slots.filter(x => x.used).length, 1);
  } finally { g.close(); }
});

test('Gateway antwortet nicht', async () => {
  const sock = dgram.createSocket('udp4');
  await new Promise(r => sock.bind(0, '127.0.0.1', r));
  const port = sock.address().port; // Port offen, aber stumm
  try {
    const s = await gw.gatewayStatus('127.0.0.1', port, { timeoutMs: 300 });
    assert.equal(s.reachable, false);
    assert.equal(s.error, 'Gateway antwortet nicht');
  } finally { sock.close(); }
});
