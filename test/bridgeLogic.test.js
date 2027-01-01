'use strict';

// Unit-Tests fuer bin/bridgeLogic.js - ohne Bus, ohne Miniserver.
// Ausfuehren (Node >= 18):  node --test test/*.test.js

const test = require('node:test');
const assert = require('node:assert/strict');
const L = require('../bin/bridgeLogic');

test('toBool / toInterval', () => {
  for (const v of [true, 1, '1', 'true', 'ja', 'X', ' on ']) assert.equal(L.toBool(v), true, String(v));
  for (const v of [false, 0, '0', 'false', 'nein', '', null, undefined]) assert.equal(L.toBool(v), false, String(v));
  assert.equal(L.toInterval(60, 5), 60);
  assert.equal(L.toInterval('61', 5), 61);
  assert.equal(L.toInterval(1, 5), 5, 'Untergrenze');
  assert.equal(L.toInterval(0, 5), 0);
  assert.equal(L.toInterval('', 5), 0);
  assert.equal(L.toInterval('abc', 5), 0);
  assert.equal(L.toInterval(-3, 5), 0);
});

test('Punkt 1: Initial-Dump nach Bridge-Start wird nicht gesendet', () => {
  const f = new L.LoxChangeFilter();
  f.newConnection();
  assert.equal(f.shouldSend('a', 1, false), false, 'erster Wert: nur merken');
  assert.equal(f.shouldSend('a', 0, false), true, 'echte Aenderung');
  assert.equal(f.shouldSend('a', 0, false), false, 'gleicher Wert');
  assert.equal(f.shouldSend('a', 1, false), true);
});

test('Punkt 1: Reconnect-Dump mit unveraenderten Werten wird nicht gesendet', () => {
  const f = new L.LoxChangeFilter();
  f.newConnection();
  f.shouldSend('a', 1, false);
  f.shouldSend('b', 22.5, false);
  f.newConnection(); // Miniserver-Neustart
  assert.equal(f.shouldSend('a', 1, false), false);
  assert.equal(f.shouldSend('b', 23, false), true, 'waehrend der Trennung geaendert');
});

test('Punkt 1: send_on_connect sendet den Dump jeder Verbindung', () => {
  const f = new L.LoxChangeFilter();
  f.newConnection();
  assert.equal(f.shouldSend('a', 1, true), true, 'erster Wert');
  assert.equal(f.shouldSend('a', 1, true), false, 'danach nur Aenderungen');
  f.newConnection();
  assert.equal(f.shouldSend('a', 1, true), true, 'nach Reconnect erneut');
});

test('Punkt 1: Snapshot ueberlebt Bridge-Neustart', () => {
  const f1 = new L.LoxChangeFilter();
  f1.newConnection();
  f1.shouldSend('a', 1, false);
  f1.shouldSend('b', 5, false);
  const snap = JSON.parse(JSON.stringify(f1.snapshot()));

  const f2 = new L.LoxChangeFilter();
  f2.load(snap);
  f2.newConnection();
  assert.equal(f2.shouldSend('a', 1, false), false, 'unveraendert');
  assert.equal(f2.shouldSend('b', 6, false), true, 'geaendert waehrend Bridge aus war');
  assert.equal(f2.shouldSend('c', 1, false), false, 'unbekannt: nur merken');
});

test('Punkt 7: Echo-Unterdrueckung', () => {
  const g = new L.EchoGuard(1000);
  const b = (h) => Buffer.from(h, 'hex');
  g.noteBusValue('1/2/3', b('80'), 10000);
  assert.equal(g.isEcho('1/2/3', b('80'), 10500), true, 'gleiche Bytes innerhalb 1 s');
  assert.equal(g.isEcho('1/2/3', b('81'), 10500), false, 'anderer Wert');
  assert.equal(g.isEcho('1/2/4', b('80'), 10500), false, 'andere GA');
  assert.equal(g.isEcho('1/2/3', b('80'), 11000), false, 'Fenster abgelaufen');
  assert.equal(new L.EchoGuard(0).isEcho('1/2/3', b('80'), 10000), false, '0 = aus');
});

test('Punkt 2: Leseanfragen gedrosselt und ohne Doppelte', (t) => {
  t.mock.timers.enable({ apis: ['setInterval'] });
  const sent = [];
  let online = true;
  const q = new L.ReadQueue(10, (a) => sent.push(a), () => online);
  q.enqueue(['1/2/1', '1/2/2', '1/2/1']);
  q.enqueue('1/2/2');
  assert.equal(q.size, 2, 'Doppelte entfernt');
  t.mock.timers.tick(99);
  assert.deepEqual(sent, [], 'noch nichts vor 100 ms');
  t.mock.timers.tick(1);
  assert.deepEqual(sent, ['1/2/1']);
  online = false;
  t.mock.timers.tick(500);
  assert.deepEqual(sent, ['1/2/1'], 'angehalten solange offline');
  online = true;
  t.mock.timers.tick(100);
  assert.deepEqual(sent, ['1/2/1', '1/2/2']);
  q.enqueue('1/2/1');
  t.mock.timers.tick(100);
  assert.deepEqual(sent, ['1/2/1', '1/2/2', '1/2/1'], 'nach dem Senden erneut einreihbar');
  q.stop();
});

test('Punkt 2: Rate wird begrenzt', () => {
  assert.equal(new L.ReadQueue(10, () => {}).intervalMs, 100);
  assert.equal(new L.ReadQueue(1000, () => {}).intervalMs, 20, 'max 50/s');
  assert.equal(new L.ReadQueue(0, () => {}).intervalMs, 100, 'Standard 10/s');
});

test('Punkt 8: Gesamtzustand', () => {
  const base = { mqtt: true, lox: true, knxService: 'active', lastKnxRx: 1000, now: 60000, knxTimeoutSec: 300 };
  assert.deepEqual(L.assessHealth(base), { ok: true, reasons: [] });
  assert.equal(L.assessHealth({ ...base, mqtt: false }).ok, false);
  assert.equal(L.assessHealth({ ...base, lox: false }).ok, false);
  assert.equal(L.assessHealth({ ...base, loxStates: false }).ok, false, 'angemeldet, aber keine Zustaende');
  assert.deepEqual(L.assessHealth({ ...base, loxStates: false }).reasons, ['Loxone sendet keine Zustaende']);
  assert.deepEqual(L.assessHealth({ ...base, lox: false, loxStates: false }).reasons, ['Loxone nicht verbunden'], 'nicht doppelt melden');
  assert.equal(L.assessHealth({ ...base, knxService: 'failed' }).ok, false);
  assert.equal(L.assessHealth({ ...base, knxService: undefined }).ok, true, 'Dienststatus unbekannt -> nicht gewertet');
  assert.equal(L.assessHealth({ ...base, lastKnxRx: 0 }).ok, false, 'noch nie etwas empfangen');
  assert.equal(L.assessHealth({ ...base, now: 1000 + 301000 }).ok, false, 'Timeout');
  assert.equal(L.assessHealth({ ...base, lastKnxRx: 0, knxTimeoutSec: 0 }).ok, true, 'Timeout-Pruefung aus');
});

test('knx-mqtt-Topics', () => {
  assert.equal(L.valueTopicAddr('knx/', 'knx/1/2/3'), '1/2/3');
  assert.equal(L.valueTopicAddr('knx', 'knx/14/1/1'), '14/1/1');
  assert.equal(L.valueTopicAddr('knx/', 'knx/0/0/24'), '0/0/24');
  assert.equal(L.valueTopicAddr('knx/', 'knx/1/2/3/read'), null, 'eigene Leseanfrage');
  assert.equal(L.valueTopicAddr('knx/', 'knx/1/2/3/write-bytes'), null, 'eigener Schreibbefehl');
  assert.equal(L.valueTopicAddr('knx/', 'knxlox/write/1/2/3'), null);
  assert.equal(L.valueTopicAddr('knx/', 'knx/a/b/c'), null);
  assert.equal(L.isGroupAddress('0/0/24'), true);
  assert.equal(L.isGroupAddress(' 1/2/1 '), true);
  assert.equal(L.isGroupAddress('1.2.1'), false);
  assert.equal(L.isGroupAddress(''), false);
});

test('Stoerungsprotokoll', () => {
  const t = new L.IncidentTracker(3);
  const ok = { ok: true, reasons: [] };
  const bad = (...r) => ({ ok: false, reasons: r });
  assert.equal(t.update(ok, 1000), null, 'ok ohne offene Stoerung');
  const s = t.update(bad('seit 125 s kein KNX-Telegramm'), 2000, { last_knx_addr: '0/0/24' });
  assert.equal(s.type, 'start');
  assert.equal(t.update(bad('seit 155 s kein KNX-Telegramm'), 3000), null, 'gleicher Grund, anderer Text -> nur ein Eintrag');
  const c = t.update(bad('Loxone nicht verbunden'), 4000);
  assert.equal(c.type, 'change');
  const e = t.update(ok, 5000);
  assert.equal(e.type, 'end');
  assert.equal(e.incident.end - e.incident.start, 3000);
  assert.equal(t.list.length, 1);
  assert.deepEqual(t.list[0].detail, { last_knx_addr: '0/0/24' });
  // Begrenzung auf max Eintraege, neueste zuerst
  for (let i = 0; i < 5; i++) { t.update(bad('x' + i), 10000 + i * 10); t.update(ok, 10005 + i * 10); }
  assert.equal(t.list.length, 3);
  assert.deepEqual(t.list[0].reasons, ['x4']);
  // Laden: offene Stoerung vom vorherigen Lauf wird geschlossen
  const t2 = new L.IncidentTracker(3);
  t2.load(JSON.parse(JSON.stringify([{ start: 1, end: null, reasons: ['a'] }, { start: 0, end: 1, reasons: ['b'] }, 'kaputt'])), 99);
  assert.equal(t2.list.length, 2);
  assert.equal(t2.list[0].end, 99);
  assert.equal(t2.list[0].endedBy, 'Bridge neu gestartet');
});

test('KNX-Waechter: wann eingreifen', () => {
  const s = new L.KnxSupervisor();
  const base = { serviceState: 'active', serviceSince: 1000, lastKnxRx: 100000, now: 110000, knxTimeoutSec: 120 };
  assert.equal(s.need(base), null, 'laeuft und Telegramme kommen');
  assert.equal(s.need({ ...base, serviceState: undefined }), null, 'Zustand unbekannt');
  assert.equal(s.need({ ...base, serviceState: 'activating' }), 'knx-mqtt activating');
  assert.equal(s.need({ ...base, serviceState: 'failed' }), 'knx-mqtt failed');
  assert.match(s.need({ ...base, lastKnxRx: 0, now: 200000 }), /seit 199 s kein KNX-Telegramm/);
  assert.equal(s.need({ ...base, lastKnxRx: 0, serviceSince: 150000, now: 200000 }), null, 'gerade erst gestartet');
  assert.equal(s.need({ ...base, lastKnxRx: 0, now: 200000, knxTimeoutSec: 0 }), null, 'Timeout aus');
});

test('KNX-Waechter: wachsende Wartezeit', () => {
  const s = new L.KnxSupervisor();
  assert.equal(s.due(0), true);
  assert.deepEqual([s.schedule(0), s.schedule(0), s.schedule(0), s.schedule(0), s.schedule(0)], [30, 60, 120, 300, 300]);
  assert.equal(s.due(299000), false);
  assert.equal(s.due(300000), true);
  s.reset();
  assert.equal(s.schedule(0), 30, 'nach Erfolg wieder von vorn');
});

test('systemd-Zeitstempel', () => {
  assert.equal(L.parseSystemdTime('Fri 2027-01-01 21:55:24 CET'), new Date(2027, 0, 1, 21, 55, 24).getTime());
  assert.equal(L.parseSystemdTime(''), null);
  assert.equal(L.parseSystemdTime('n/a'), null);
});
