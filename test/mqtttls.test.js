'use strict';
const test = require('node:test');
const assert = require('node:assert');
const m = require('../bin/mqtttls');

const conn = { host: 'localhost', port: 1883 };

test('brokerTarget: ohne TLS bleibt alles wie in general.json', () => {
  assert.deepStrictEqual(m.brokerTarget({}, conn), { tls: false, host: 'localhost', port: 1883, broker: 'mqtt://localhost:1883' });
});

test('brokerTarget: TLS mit Port und abweichender Adresse', () => {
  const t = m.brokerTarget({ mqtt_tls: true, mqtt_tls_port: 8884, mqtt_tls_host: '192.168.1.12' }, conn);
  assert.deepStrictEqual(t, { tls: true, host: '192.168.1.12', port: 8884, broker: 'mqtts://192.168.1.12:8884' });
  assert.strictEqual(m.brokerTarget({ mqtt_tls: true }, conn).port, 8883);
  // mqtt_tls_host gilt nur mit TLS
  assert.strictEqual(m.brokerTarget({ mqtt_tls: false, mqtt_tls_host: '1.2.3.4' }, conn).host, 'localhost');
});

test('connectOptions: TLS prueft Zertifikate immer', () => {
  const o = m.connectOptions('/nicht/vorhanden', m.brokerTarget({ mqtt_tls: true }, conn));
  assert.strictEqual(o.protocol, 'mqtts');
  assert.strictEqual(o.rejectUnauthorized, true);
  assert.strictEqual(o.minVersion, 'TLSv1.2');
  assert.strictEqual(o.ca, undefined);
});

test('hostMatches/suggestHost', () => {
  assert.ok(m.hostMatches('192.168.1.12', ['192.168.1.12']));
  assert.ok(m.hostMatches('a.example.org', ['*.example.org']));
  assert.ok(!m.hostMatches('localhost', ['192.168.1.12']));
  assert.strictEqual(m.suggestHost('localhost', ['192.168.1.12']), '192.168.1.12');
  assert.strictEqual(m.suggestHost('192.168.1.12', ['192.168.1.12']), '');
});

test('classify', () => {
  assert.strictEqual(m.classify({ code: 'ERR_TLS_CERT_ALTNAME_INVALID' }, true), 'tls_name');
  assert.strictEqual(m.classify({ code: 'DEPTH_ZERO_SELF_SIGNED_CERT' }, true), 'tls_untrusted');
  assert.strictEqual(m.classify({ code: 'ECONNREFUSED' }, true), 'refused');
  assert.strictEqual(m.classify({ code: 5, message: 'Connection refused: Not authorized' }, false), 'auth');
  assert.strictEqual(m.classify({ code: 'ERR_SSL_WRONG_VERSION_NUMBER' }, true), 'tls_on_plain_port');
});

test('parseCertificates lehnt Nicht-Zertifikate ab', () => {
  assert.throws(() => m.parseCertificates(Buffer.from('hallo')), /not_a_certificate/);
});
