#!/usr/bin/perl
# KNXtoLOX Haupt-UI — eine einzige Single-Page-App, ersetzt die bisherigen
# settings.html/groupaddresses.html/log.cgi. Optik 1:1 an MiraiPanel angelehnt
# (siehe MiraiPanel/webfrontend/htmlauth/index.php), Klasse .mp-app -> .kx-app.
use LoxBerry::System;
use LoxBerry::Web;
use CGI;
use strict;
use warnings;

my $cgi = CGI->new;
# LoxBerry::Web::lbheader() sendet den HTTP-Header selbst (Web.pm head()); ein zusaetzliches
# $cgi->header landete als Text "Content-Type: ..." vor <html>, wodurch der Browser die
# Favicons im <head> ignorierte (Tab ohne Symbol). $htmlhead wird von head() nach den
# LoxBerry-Standard-Favicons eingefuegt. Eine favicon.ico (wie bei MiraiBridge) setzt sich in
# Chrome gegen LoxBerrys PNG-Favicons mit sizes="16x16/32x32" durch, ein PNG ohne sizes nicht.
our $htmlhead = '<link rel="icon" type="image/x-icon" href="favicon.ico">';
LoxBerry::Web::lbheader("KNX-MQTT Bridge");
print <<'HTML';
<style>
.kx-app {
  --bg:      var(--lb-bg, #f7f7f7);
  --surface: var(--lb-card-bg, #fff);
  --surf2:   var(--lb-input-bg, #f5f5f5);
  --brd:     var(--lb-border-color, #e5e5e5);
  --txt:     var(--lb-text, #171717);
  --txt2:    var(--lb-text-muted, #737373);
  --acc:     var(--lb-primary, #6dac20);
  --warn:    var(--lb-warning, #ca8a04);
  --danger:  var(--lb-danger, #dc2626);
  --radius:  var(--lb-radius, 12px);
  color: var(--txt); font: 14px/1.5 system-ui, sans-serif;
}
.kx-app, .kx-app * { box-sizing: border-box; margin: 0; padding: 0; }

.kx-app .shell { display: flex; min-height: 640px; background: var(--bg); border-radius: var(--radius); overflow: hidden; border: 1px solid var(--brd); }
.kx-app .sidebar { width: 220px; background: var(--surface); border-right: 1px solid var(--brd); display: flex; flex-direction: column; flex-shrink: 0; }
.kx-app .sidebar-logo { padding: 20px 18px 12px; font-size: 17px; font-weight: 700; color: var(--acc); letter-spacing: -.3px; border-bottom: 1px solid var(--brd); }
.kx-app .sidebar-logo span { color: var(--txt2); font-weight: 400; font-size: 12px; display: block; margin-top: 2px; }
.kx-app .nav { flex: 1; padding: 8px 0; }
.kx-app .nav-item { display: flex; align-items: center; gap: 10px; padding: 10px 18px; cursor: pointer; color: var(--txt2); border-left: 3px solid transparent; transition: all .15s; }
.kx-app .nav-item:hover { color: var(--txt); background: var(--surf2); }
.kx-app .nav-item.active { color: var(--acc); border-left-color: var(--acc); background: rgba(102,205,0,.07); }
.kx-app .main { flex: 1; overflow: hidden; padding: 28px; min-height: 0; display: flex; flex-direction: column; }

.kx-app .page { display: none; }
.kx-app .page.active { display: flex; flex-direction: column; flex: 1; min-height: 0; overflow-y: auto; }
.kx-app h2 { font-size: 18px; font-weight: 600; margin-bottom: 20px; }
.kx-app h3 { font-size: 14px; font-weight: 600; margin-bottom: 14px; color: var(--txt2); text-transform: uppercase; letter-spacing: .5px; }
.kx-app .card { background: var(--surface); border: 1px solid var(--brd); border-radius: var(--radius); padding: 20px; margin-bottom: 16px; }
.kx-app .card-title { font-size: 15px; font-weight: 600; margin-bottom: 16px; }
.kx-app .card-title-row { display: flex; align-items: center; justify-content: space-between; margin-bottom: 16px; }
.kx-app .card-title-row .card-title { margin-bottom: 0; }
.kx-app .card-toggle { cursor: pointer; color: var(--txt2); font-size: 12px; user-select: none; }
.kx-app .card-toggle:hover { color: var(--txt); }
.kx-app .log-hidden { display: none; }
.kx-app .hint { font-size: 12px; color: var(--txt2); margin-top: 6px; }

.kx-app select {
  /* !important auf Farb-/Rahmen-Eigenschaften: irgendetwas (LoxBerrys eigenes
     Chrome-CSS oder Browser-Zwangsfarben fuer native Formularelemente)
     ueberschreibt sonst genau diese Werte bei <select>/<input type=checkbox>,
     obwohl alle anderen Elemente (Textfelder, Buttons, Cards) korrekt das
     dunkle Theme uebernehmen - auf echter Hardware beobachtet. */
  background-color: var(--surf2) !important;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'%3E%3Cpath fill='%23888' d='M6 8L1 3h10z'/%3E%3C/svg%3E");
  background-repeat: no-repeat; background-position: right 12px center;
  appearance: none; -webkit-appearance: none; -moz-appearance: none;
  border: 1px solid var(--brd) !important; border-radius: 8px; padding: 9px 32px 9px 12px;
  color: var(--txt) !important; font-size: 14px; outline: none; cursor: pointer;
}
.kx-app select:focus { border-color: var(--acc) !important; box-shadow: 0 0 0 3px rgba(102,205,0,.15); }
.kx-app select option { background: var(--surf2) !important; color: var(--txt) !important; }
.kx-app input[type=text], .kx-app input[type=number], .kx-app input[type=password], .kx-app input[type=file] {
  background: var(--surf2); border: 1px solid var(--brd); border-radius: 8px; padding: 9px 12px; color: var(--txt); font-size: 14px; outline: none;
}
.kx-app input:focus { border-color: var(--acc); }
/* Eigener div-basierter Toggle statt <input type=checkbox>: jQuery Mobile
   (Teil von LoxBerrys Chrome) "verbessert" native Checkboxen automatisch zu
   seinem eigenen .ui-checkbox/.ui-btn-Widget - weder data-enhance="false"
   auf dem Container noch data-role="none" auf dem <input> selbst hat das
   auf echter Hardware verhindert (beides ausprobiert, siehe Git-Historie/
   Notizen). Ein <div> hat fuer jQuery Mobile kein erkennbares
   Formular-Element-Muster und wird deshalb gar nicht erst angefasst.
   Zustand wird ueber data-checked="true"/"false" gehalten, siehe
   toggleSwitch()/isToggled()/setToggled() im Script unten. */
.kx-app .toggle {
  width: 36px; height: 20px; min-width: 36px; flex-shrink: 0;
  border-radius: 10px; background: var(--surf2); border: 1px solid var(--brd);
  position: relative; cursor: pointer; transition: background .15s, border-color .15s;
}
.kx-app .toggle::after {
  content: ''; position: absolute; top: 1px; left: 1px;
  width: 16px; height: 16px; border-radius: 50%; background: var(--txt2);
  transition: transform .15s, background .15s;
}
.kx-app .toggle[data-checked="true"] { background: var(--acc); border-color: var(--acc); }
.kx-app .toggle[data-checked="true"]::after { transform: translateX(16px); background: #000; }
.kx-app .checkfield label { flex: 1; cursor: pointer; }

.kx-app .field { margin-bottom: 14px; }
.kx-app .field label { display: block; font-size: 12px; color: var(--txt2); margin-bottom: 5px; }
.kx-app .field input, .kx-app .field select { width: 100%; }
.kx-app .row { display: flex; gap: 12px; }
.kx-app .row .field { flex: 1; }
.kx-app .checkfield { display: flex; align-items: center; gap: 8px; margin-bottom: 14px; }

.kx-app .btn { display: inline-flex; align-items: center; gap: 7px; padding: 9px 16px; border-radius: 8px; border: none; cursor: pointer; font-size: 14px; font-weight: 500; transition: opacity .15s; }
.kx-app .btn:hover { opacity: .85; }
.kx-app .btn-primary { background: var(--acc); color: #000; }
.kx-app .btn-secondary { background: var(--surf2); color: var(--txt); border: 1px solid var(--brd); }
.kx-app .btn-danger { background: var(--danger); color: #fff; }
.kx-app .btn-sm { padding: 6px 12px; font-size: 13px; }
.kx-app .btn-group { display: flex; gap: 10px; margin-top: 18px; margin-bottom: 20px; flex-wrap: wrap; }

.kx-app table.ga-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.kx-app table.ga-table th { text-align: left; color: var(--txt2); font-weight: 600; padding: 6px 8px; border-bottom: 1px solid var(--brd); font-size: 11px; text-transform: uppercase; letter-spacing: .3px; }
/* !important: gleiche Verteidigung wie bei select/toggle oben - LoxBerrys
   eigenes Chrome-CSS greift auch Tabellenzellen an und ueberschreibt sonst
   Textfarben mit einem zu dunklen/kontrastarmen Grauton auf dem dunklen Theme. */
.kx-app table.ga-table td { padding: 5px 8px; border-bottom: 1px solid var(--brd); color: var(--txt) !important; }
.kx-app table.ga-table input, .kx-app table.ga-table select { width: 100%; padding: 6px 8px; font-size: 13px; }
.kx-app table.ga-table .ga-del { cursor: pointer; color: var(--danger); font-size: 16px; }
.kx-app table.ga-table td.mono { font-variant-numeric: tabular-nums; color: var(--txt2) !important; white-space: nowrap; }
.kx-app table.ga-table .ga-opts { display: grid; grid-template-columns: auto 64px; gap: 3px 6px; align-items: center; font-size: 11px; color: var(--txt2); white-space: nowrap; }
.kx-app table.ga-table .ga-opts input[type=number] { padding: 4px 6px; font-size: 12px; }
.kx-app table.ga-table .ga-opts input[type=checkbox] { width: auto; justify-self: start; }
.kx-app .map-toolbar { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin: 12px 0; }
.kx-app .map-toolbar input { flex: 1 1 260px; }
.kx-app .map-toolbar select { flex: 0 0 auto; width: auto; }
.kx-app table.map-table td { vertical-align: top; }
.kx-app table.map-table tr.map-room td { background: var(--surf2); font-weight: 600; font-size: 12px; text-transform: uppercase; letter-spacing: .4px; color: var(--txt2) !important; padding-top: 10px; }
.kx-app .map-sub { font-size: 12px; color: var(--txt2); }
.kx-app .map-live { font-size: 12px; color: var(--txt2); font-variant-numeric: tabular-nums; }
.kx-app .map-live b { color: var(--txt); font-weight: 600; }
.kx-app .pill { display: inline-block; padding: 1px 8px; border-radius: 20px; font-size: 11px; font-weight: 600; white-space: nowrap; margin-right: 6px; cursor: help; }
.kx-app .pill.ok { background: rgba(109,172,32,.16); color: #5f9a1c; }
.kx-app .pill.warn { background: rgba(202,138,4,.16); color: #b07806; }
.kx-app .pill.err { background: rgba(220,38,38,.14); color: #c62828; }
.kx-app .pill.off { background: var(--surf2); color: var(--txt2); }
.kx-app .chip { display: inline-block; padding: 0 6px; border: 1px solid var(--brd); border-radius: 6px; font-size: 11px; color: var(--txt2); margin: 2px 4px 0 0; }
@media print {
  .kx-app .sidebar, .kx-app .map-toolbar, .kx-app .btn, .kx-app .toast { display: none !important; }
  .kx-app .shell { border: none; }
  .kx-app .main { padding: 0; overflow: visible; }
  .kx-app table.map-table { font-size: 11px; }
  .kx-app table.map-table tr { break-inside: avoid; }
}
.kx-app .health-reasons { margin-top: 6px; font-size: 13px; color: var(--danger); }
.kx-app .dir-badge { display: inline-block; padding: 2px 9px; border-radius: 20px; font-size: 11px; font-weight: 600; white-space: nowrap; }
.kx-app .dir-badge.knx-lox { background: rgba(109,172,32,.16); color: #8fd13f; }
.kx-app .dir-badge.lox-knx { background: rgba(202,138,4,.16); color: #e0ad1f; }
.kx-app .dir-badge.zeitgeber { background: rgba(59,130,246,.16); color: #6ea8fe; }
.kx-app .dir-badge.mqtt-knx { background: rgba(168,85,247,.16); color: #c084fc; }
.kx-app .dir-badge.zyklisch { background: rgba(20,184,166,.16); color: #2dd4bf; }

.kx-app .badge { font-size: 11px; padding: 3px 8px; border-radius: 20px; background: var(--surf2); color: var(--txt2); border: 1px solid var(--brd); }
.kx-app .status-bar { display: flex; align-items: center; gap: 8px; padding: 10px 14px; background: var(--surf2); border-radius: 8px; margin-bottom: 16px; font-size: 13px; }
.kx-app .status-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--txt2); flex-shrink: 0; }
.kx-app .status-dot.ok { background: var(--acc); }
.kx-app .status-dot.err { background: var(--danger); }
.kx-app pre.log { background: #111; color: #0f0; padding: 12px; border-radius: 8px; overflow: auto; max-height: 45vh; font-size: 12px; }
.kx-app .toast { position: fixed; bottom: 24px; right: 24px; background: var(--surf2); border: 1px solid var(--brd); border-radius: 10px; padding: 12px 18px; font-size: 13px; box-shadow: 0 4px 20px rgba(0,0,0,.5); transform: translateY(80px); opacity: 0; transition: all .25s; z-index: 999; }
.kx-app .toast.show { transform: translateY(0); opacity: 1; }
.kx-app .toast.ok  { border-color: var(--acc); }
.kx-app .toast.err { border-color: var(--danger); }
.kx-app .divider { border: none; border-top: 1px solid var(--brd); margin: 20px 0; }

/* UUID-Picker-Modal (Gruppenadressen-Tabelle -> Loxone-Objekt auswaehlen) */
.kx-app .modal-backdrop { display: none; position: fixed; inset: 0; background: rgba(0,0,0,.6); z-index: 1000; align-items: center; justify-content: center; }
.kx-app .modal-backdrop.show { display: flex; }
.kx-app .modal { background: var(--surface); border: 1px solid var(--brd); border-radius: var(--radius); width: 480px; max-width: 92vw; max-height: 80vh; display: flex; flex-direction: column; padding: 20px; }
.kx-app .modal-list { overflow-y: auto; flex: 1; margin-top: 10px; display: flex; flex-direction: column; gap: 2px; }
.kx-app .modal-item { padding: 8px 10px; border-radius: 6px; cursor: pointer; }
.kx-app .modal-item:hover { background: var(--surf2); }
.kx-app .modal-item .name { font-weight: 500; }
.kx-app .modal-item .meta { font-size: 11px; color: var(--txt2); }

@media (max-width: 680px) {
  .kx-app .shell { flex-direction: column; min-height: 0; overflow: visible; border-radius: 0; border: none; }
  .kx-app .sidebar { width: 100%; flex-direction: row; flex-shrink: 0; border-right: none; border-bottom: 1px solid var(--brd); }
  .kx-app .sidebar-logo { display: none; }
  .kx-app .nav { flex-direction: row; padding: 0; overflow-x: auto; }
  .kx-app .nav-item { flex-direction: column; gap: 3px; padding: 10px 14px; font-size: 11px; white-space: nowrap; border-left: none; border-bottom: 3px solid transparent; min-height: 52px; justify-content: center; align-items: center; }
  .kx-app .nav-item.active { border-left-color: transparent; border-bottom-color: var(--acc); }
  .kx-app .main { padding: 16px; overflow-y: visible; display: block; }
  .kx-app .row { flex-direction: column; gap: 0; }
  .kx-app .toast { left: 12px; right: 12px; bottom: 12px; }
}
</style>

<!-- LoxBerrys Chrome laedt jQuery Mobile, das <select>/<input> automatisch in
     eigene Widgets "aufwertet" (z.B. <select> -> <div class="ui-select"> mit
     eigenem <div class="ui-btn"><span>), was unser .kx-app-CSS komplett
     aussticht UND den sichtbaren Button nie mit programmatisch gesetzten
     Werten synchronisiert (auf echter Hardware beobachtet: leere
     <span>&nbsp;</span> trotz korrekt befuellter <option>-Liste).
     data-enhance="false" auf dem Container ALLEIN reichte nicht (weiterhin
     beobachtet) - der zuverlaessige Weg ist data-role="none" DIREKT auf
     jedem einzelnen <select>/<input> (siehe unten), das ist jQuery Mobiles
     dokumentierter Pro-Element-Opt-out. data-enhance="false" bleibt als
     zusaetzliche Absicherung stehen, ist aber nicht mehr der tragende Fix. -->
<div class="kx-app" data-enhance="false">
<div class="shell">

<aside class="sidebar">
  <div class="sidebar-logo">KNXtoLOX<span>KNX &lt;-&gt; Loxone Bruecke</span></div>
  <nav class="nav">
    <div class="nav-item active" data-page="overview">Übersicht</div>
    <div class="nav-item" data-page="bus">Bus-Verbindung</div>
    <div class="nav-item" data-page="mqtt">MQTT</div>
    <div class="nav-item" data-page="groupaddresses">Gruppenadressen</div>
    <div class="nav-item" data-page="mappings">Zuordnungen</div>
    <div class="nav-item" data-page="status">Status</div>
    <div class="nav-item" data-page="debug">Debug</div>
  </nav>
</aside>

<main class="main">

  <section id="page-overview" class="page active">
    <h2>Übersicht</h2>
    <div class="card">
      <div class="card-title">Dienste</div>
      <div class="status-bar"><span class="status-dot" id="dot-engine"></span><span id="txt-engine">knx-mqtt (KNX-Bus &lt;-&gt; MQTT) ...</span></div>
      <div class="status-bar"><span class="status-dot" id="dot-bridge"></span><span id="txt-bridge">Node-Bridge (MQTT &lt;-&gt; Loxone) ...</span></div>
      <div class="status-bar"><span class="status-dot" id="dot-health0"></span><span id="txt-health0">Gesamtzustand ...</span></div>
    </div>
    <div class="card">
      <div class="card-title">Gruppenadressen</div>
      <div id="ga-summary" class="hint">laedt ...</div>
    </div>
    <div class="card">
      <div class="card-title">Konfiguration sichern &amp; wiederherstellen</div>
      <div class="hint" style="margin-bottom:14px">
        Sichert Bus-Verbindung, MQTT-Einstellungen und die komplette
        Gruppenadressen-Tabelle als Datei — z.B. vor einer Neuinstallation
        des Plugins. Enthaelt keine Zugangsdaten (Miniserver/MQTT-Broker
        kommen ohnehin aus LoxBerry selbst, nicht aus dieser Datei).
      </div>
      <div class="btn-group">
        <button class="btn btn-secondary" onclick="exportConfig()">Konfiguration exportieren</button>
        <button class="btn btn-secondary" onclick="document.getElementById('import-file-input').click()">Konfiguration importieren…</button>
        <input type="file" id="import-file-input" data-role="none" accept="application/json,.json" style="display:none" onchange="importConfig(this.files[0])">
      </div>
    </div>
  </section>

  <section id="page-bus" class="page">
    <h2>Bus-Verbindung</h2>
    <div class="card">
      <div class="field">
        <label>Modus</label>
        <select id="bus_mode" data-role="none">
          <option value="gira">KNX/IP-Schnittstelle oder -Router (KNXnet/IP)</option>
          <option value="knxd">Eigenes Board (knxd, z.B. NCN5121)</option>
        </select>
      </div>
    </div>

    <div class="card" id="card-gira">
      <div class="card-title">KNX/IP-Schnittstelle / -Router</div>
      <div class="hint" style="margin-bottom:14px">
        Funktioniert mit jeder KNXnet/IP-Schnittstelle bzw. jedem KNX/IP-Router (Standard-Tunneling),
        unabhängig vom Hersteller. <b>Die Schnittstelle muss mit der ETS in Betrieb genommen sein:</b>
        physikalische Adresse passend zur Linie, für <b>jeden Tunnel eine eigene freie Adresse</b>
        (z.B. 1.1.102–1.1.105) und eine <b>feste IP-Adresse</b> statt DHCP.
        Im Auslieferungszustand haben viele Schnittstellen für alle Tunnel dieselbe Adresse
        (oft 15.15.255) - dann ist nur ein Tunnel nutzbar, und die ETS oder ein kurzer Ausfall
        kann das Plugin aussperren. Ob alles passt, zeigt die Status-Seite unter „KNX-Verbindung“.
      </div>
      <div class="row">
        <div class="field"><label>IP-Adresse der Schnittstelle</label><input type="text" id="gira_gateway" data-role="none" placeholder="192.168.1.50"></div>
        <div class="field"><label>Port</label><input type="number" id="gira_port" data-role="none" placeholder="3671"></div>
      </div>
      <div class="checkfield"><div class="toggle" id="gira_tunnel" onclick="toggleSwitch('gira_tunnel')"></div><label onclick="toggleSwitch('gira_tunnel')">Tunneling (statt Routing/Multicast)</label></div>
    </div>

    <div class="card" id="card-knxd" style="display:none">
      <div class="card-title">knxd</div>
      <div class="row">
        <div class="field">
          <label>Serielles Geraet</label>
          <select id="knxd_device" data-role="none"></select>
        </div>
        <div class="field"><label>Eigene KNX-Adresse</label><input type="text" id="knxd_own_addr" data-role="none" placeholder="0.0.1"></div>
      </div>
      <div class="row">
        <div class="field"><label>Adresspool Start</label><input type="text" id="knxd_pool_start" data-role="none" placeholder="0.0.2"></div>
        <div class="field"><label>Adresspool Groesse</label><input type="number" id="knxd_pool_size" data-role="none" placeholder="10"></div>
      </div>
      <div class="checkfield"><div class="toggle" id="knxd_cache" onclick="toggleSwitch('knxd_cache')"></div><label onclick="toggleSwitch('knxd_cache')">Zustands-Cache aktivieren</label></div>
      <details>
        <summary style="cursor:pointer;color:var(--txt2);margin-bottom:12px;">Erweitert</summary>
        <div class="row">
          <div class="field">
            <label>Log-Level</label>
            <select id="knxd_loglevel" data-role="none"><option>error</option><option>warn</option><option>info</option><option>debug</option></select>
          </div>
          <div class="field"><label>Sendeverzoegerung (ms)</label><input type="number" id="knxd_send_delay" data-role="none" placeholder="0"></div>
        </div>
        <div class="checkfield"><div class="toggle" id="knxd_extra_ip_enabled" onclick="toggleSwitch('knxd_extra_ip_enabled')"></div><label onclick="toggleSwitch('knxd_extra_ip_enabled')">Zusätzliche parallele KNX/IP-Schnittstelle</label></div>
        <div class="field"><label>Extra-IP</label><input type="text" id="knxd_extra_ip" data-role="none"></div>
        <div class="checkfield"><div class="toggle" id="knxd_ets_access_enabled" onclick="toggleSwitch('knxd_ets_access_enabled')"></div><label onclick="toggleSwitch('knxd_ets_access_enabled')">ETS-Netzwerkzugriff erlauben</label></div>
        <div class="field"><label>ETS-Zugriffsport</label><input type="number" id="knxd_ets_port" data-role="none" placeholder="6720"></div>
        <div class="field"><label>Lokaler KNXnet/IP-Port</label><input type="number" id="knxd_local_ip_port" data-role="none" placeholder="3671"></div>
      </details>
    </div>

    <div class="card">
      <div class="card-title">KNX-Zeitgeber</div>
      <div class="hint" style="margin-bottom:14px">
        Sendet die aktuelle LoxBerry-Systemzeit einmal pro Minute auf die
        angegebenen Gruppenadressen (Standard-KNX-Typen DPT 10.001 Uhrzeit /
        DPT 11.001 Datum) — damit koennen KNX-Uhren/Displays am Bus die
        richtige Zeit anzeigen. Leer lassen = deaktiviert.
      </div>
      <div class="row">
        <div class="field"><label>Uhrzeit-Gruppenadresse</label><input type="text" id="time_addr" data-role="none" placeholder="z.B. 0/0/1"></div>
        <div class="field"><label>Datum-Gruppenadresse</label><input type="text" id="date_addr" data-role="none" placeholder="z.B. 0/0/2"></div>
      </div>
    </div>

    <div class="btn-group">
      <button class="btn btn-primary" onclick="saveConfig()">Speichern</button>
      <button class="btn btn-secondary" onclick="testKnx()">KNX-Verbindung testen</button>
      <button class="btn btn-secondary" onclick="testLox()">Loxone-Verbindung testen</button>
      <button class="btn btn-secondary" onclick="restartServices()">Dienste neu starten</button>
    </div>
  </section>

  <section id="page-mqtt" class="page">
    <h2>MQTT</h2>
    <div class="card">
      <div class="status-bar"><span class="status-dot ok"></span><span id="mqtt-broker-info">MQTT-Broker (aus LoxBerry) ...</span></div>
      <div class="hint">Broker-Adresse/Zugangsdaten kommen automatisch aus LoxBerrys MQTT-Gateway-Konfiguration.</div>
      <div class="divider"></div>
      <div class="row">
        <div class="field"><label>Topic-Prefix</label><input type="text" id="topic_prefix" data-role="none" placeholder="knx/"></div>
        <div class="field"><label>Client-ID (knx-mqtt)</label><input type="text" id="client_id" data-role="none" placeholder="loxberry-knxmqtt"></div>
      </div>
      <div class="field">
        <label>Miniserver</label>
        <select id="loxone_msno" data-role="none"></select>
      </div>
    </div>

    <div class="card">
      <div class="card-title">Verschlüsselung (TLS)</div>
      <div class="checkfield"><div class="toggle" id="mqtt_tls" onclick="toggleSwitch('mqtt_tls')"></div><label onclick="toggleSwitch('mqtt_tls')">MQTT über TLS (verschlüsselt)</label></div>
      <div class="hint">Gilt für beide Dienste (knx-mqtt und die Loxone-Bridge). Empfohlen, sobald der Broker einen TLS-Zugang anbietet (meist Port 8883).</div>
      <div id="tls-fields">
        <div class="divider"></div>
        <div class="row">
          <div class="field" style="max-width:160px"><label>TLS-Port</label><input type="number" id="mqtt_tls_port" data-role="none" placeholder="8883"></div>
          <div class="field"><label>Broker-Adresse laut Zertifikat (nur falls nötig)</label><input type="text" id="mqtt_tls_host" data-role="none" placeholder="leer = Host aus LoxBerry"></div>
        </div>
        <div class="hint">Ist das Zertifikat des Brokers auf eine andere IP oder einen anderen Namen ausgestellt als den Host aus LoxBerrys MQTT-Konfiguration (z.B. dort "localhost", Zertifikat auf die LAN-IP), diese Adresse hier eintragen - beide Dienste verbinden sich dann direkt damit.</div>
        <label style="font-size:13px;font-weight:600">Broker- bzw. CA-Zertifikat</label>
        <div id="ca-info" class="hint" style="margin:6px 0">...</div>
        <div class="btn-group">
          <input type="file" id="ca-file" data-role="none" accept=".pem,.crt,.cer,.der" style="display:none" onchange="uploadCa(this)">
          <button class="btn btn-secondary" onclick="document.getElementById('ca-file').click()">Zertifikat hochladen</button>
          <button class="btn btn-secondary" id="btn-ca-remove" onclick="removeCa()">Zertifikat entfernen</button>
        </div>
        <div class="hint">Für einen Broker mit selbst ausgestelltem Zertifikat (z.B. LoxBerrys Mosquitto) dessen Zertifikat bzw. CA-Datei hochladen. Ohne Upload gelten die öffentlichen Zertifizierungsstellen. Zertifikate werden immer geprüft. Nach Upload oder Entfernen speichern - erst dann übernehmen die Dienste die Änderung.</div>
      </div>
      <div class="divider"></div>
      <div class="btn-group"><button class="btn btn-secondary" onclick="testMqtt()">Verbindung testen</button></div>
      <div class="hint">Der Test nutzt die <strong>gespeicherten</strong> Einstellungen - vorher speichern.</div>
      <div id="mqtt-test-result"></div>
    </div>

    <div class="card">
      <div class="card-title">Verhalten Loxone &lt;-&gt; KNX</div>
      <div class="field">
        <label>Schreib-Topic fuer Loxone (MQTT -&gt; KNX)</label>
        <input type="text" id="mqtt_write_prefix" data-role="none" placeholder="knxlox/write/">
        <div class="hint">Loxone sendet ueber einen virtuellen Ausgang und das LoxBerry-MQTT-Gateway
          z.B. <code>publish knxlox/write/1/2/3 &lt;v&gt;</code> - der DPT kommt aus der
          Gruppenadressen-Tabelle. Nur Adressen aus der Tabelle werden angenommen, Retain wird ignoriert.
          Als Platzhalter fuer den Wert nur <code>&lt;v&gt;</code> verwenden.</div>
      </div>
      <div class="checkfield"><div class="toggle" id="read_on_connect" onclick="toggleSwitch('read_on_connect')"></div><label onclick="toggleSwitch('read_on_connect')">Nach jeder Loxone-Verbindung alle Eingangs-Adressen vom Bus lesen</label></div>
      <div class="row">
        <div class="field"><label>Leseanfragen pro Sekunde (max.)</label><input type="number" id="read_rate" data-role="none" min="1" max="50" placeholder="10"></div>
        <div class="field"><label>Echo-Unterdrueckung (ms, 0 = aus)</label><input type="number" id="echo_window_ms" data-role="none" min="0" placeholder="1000"></div>
      </div>
    </div>

    <div class="card">
      <div class="card-title">Heartbeat / Ausfallerkennung</div>
      <div class="hint" style="margin-bottom:14px">
        Solange MQTT, Loxone und knx-mqtt laufen und innerhalb des KNX-Timeouts ein Telegramm vom Bus
        kam, zaehlt die Bridge auf dem angegebenen virtuellen Eingang hoch. Bleibt der Wert stehen,
        ist die KNX-Anbindung gestoert (in Loxone z.B. per Watchdog-Logik ueberwachen).
        <br>Damit das nicht vom Busverkehr im Haus abhaengt, liest die Bridge in jedem Intervall die
        <b>Pruefadresse</b>. Dafuer eine Gruppenadresse waehlen, deren Geraet auf Leseanfragen antwortet
        (Lesen-Flag gesetzt, z.B. ein Aktor-Status oder Temperaturwert). Sie muss nicht in der
        Gruppenadressen-Tabelle stehen. Jedes andere Bus-Telegramm zaehlt zusaetzlich.
      </div>
      <div class="field">
        <label>Virtueller Eingang (UUID, leer = kein Zaehler)</label>
        <input type="text" id="heartbeat_uuid" data-role="none" placeholder="Loxone-UUID des virtuellen Eingangs">
      </div>
      <div class="field">
        <label>Pruefadresse (wird jedes Intervall gelesen, leer = aus)</label>
        <input type="text" id="heartbeat_probe_addr" data-role="none" placeholder="z.B. 0/0/24">
      </div>
      <div class="row">
        <div class="field"><label>Intervall (s)</label><input type="number" id="heartbeat_interval" data-role="none" min="5" placeholder="30"></div>
        <div class="field"><label>KNX-Timeout (s, 0 = aus)</label><input type="number" id="knx_timeout" data-role="none" min="0" placeholder="300"></div>
      </div>
    </div>

    <div class="btn-group">
      <button class="btn btn-primary" onclick="saveConfig()">Speichern</button>
    </div>
  </section>

  <section id="page-groupaddresses" class="page">
    <h2>Gruppenadressen</h2>
    <div class="card">
      <div class="card-title">ETS-Projekt importieren</div>
      <div class="row">
        <div class="field"><label>.knxproj-Datei</label><input type="file" id="knxproj_file" data-role="none"></div>
        <div class="field"><label>Passwort (optional)</label><input type="password" id="knxproj_password" data-role="none"></div>
      </div>
      <button class="btn btn-secondary btn-sm" onclick="importEts()">Importieren</button>
      <span class="hint" id="ets-status"></span>
    </div>
    <div class="card">
      <div class="card-title">CSV Import/Export</div>
      <div class="row">
        <div class="field"><label>CSV-Datei</label><input type="file" id="csv_file" data-role="none"></div>
      </div>
      <button class="btn btn-secondary btn-sm" onclick="importCsv()">Importieren</button>
      <button class="btn btn-secondary btn-sm" onclick="location.href='api.cgi?action=export_csv'">Exportieren</button>
    </div>
    <div class="card">
      <div class="card-title">Tabelle</div>
      <div class="hint" style="margin-bottom:10px">
        DPT als Freitext (z.B. "9.001") - die Vorschlagsliste zeigt gaengige
        Typen, ist aber keine feste Auswahl: jeder in der ETS vorkommende
        Datenpunkttyp kann eingetragen werden, auch wenn er nicht in der
        Liste steht.
        <br><b>Optionen:</b> "Lesen" fragt die Adresse zyklisch vom Bus ab (Eingang, min. 10 s),
        "Zyklisch" sendet den letzten Loxone-Wert periodisch erneut auf den Bus (Ausgang, min. 10 s),
        "Bei Connect" schreibt den Loxone-Wert auch direkt nach jeder (Re-)Verbindung - standardmaessig
        wird nach einem Neustart nichts gesendet, nur echte Aenderungen.
      </div>
      <!-- Freitext+Datalist statt fester <select>-Optionen: reale ETS-Projekte
           nutzen deutlich mehr DPT-Subtypen als eine von uns gepflegte Liste
           je abdecken koennte. Ein <select> ohne passende <option> wuerde
           beim naechsten Speichern still auf die erste Option zurueckfallen
           und den echten (importierten) DPT ueberschreiben - siehe Notizen. -->
      <datalist id="dpt-suggestions">
        <option value="1.001"><option value="1.010"><option value="3.007">
        <option value="5.001"><option value="5.004"><option value="5.010">
        <option value="6.010">
        <option value="7.001"><option value="8.001">
        <option value="9.001"><option value="9.004"><option value="9.007"><option value="9.008">
        <option value="12.001"><option value="13.001"><option value="13.010">
        <option value="10.001"><option value="11.001">
        <option value="14.001">
        <option value="16.000"><option value="16.001">
        <option value="17.001"><option value="18.001"><option value="20.102">
        <option value="232.600">
        <option value="raw">
      </datalist>
      <div style="overflow-x:auto">
        <table class="ga-table">
          <thead><tr>
            <th>Gruppenadresse</th><th>DPT</th><th>Bezeichnung</th>
            <th>Loxone-Eingang (KNX-&gt;Lox)</th><th>Loxone-Ausgang (Lox-&gt;KNX)</th><th>Optionen</th><th></th>
          </tr></thead>
          <tbody id="ga-tbody"></tbody>
        </table>
      </div>
      <div class="btn-group">
        <button class="btn btn-secondary btn-sm" onclick="addGaRow()">+ Zeile</button>
        <button class="btn btn-primary" onclick="saveGaRows()">Speichern</button>
      </div>
    </div>
  </section>

  <section id="page-mappings" class="page">
    <h2>Zuordnungen</h2>
    <div class="card">
      <div class="hint">
        Wer hängt woran? Jede Gruppenadresse mit dem Loxone-Baustein, den sie steuert
        (KNX &rarr; Loxone) bzw. dessen Zustand sie auf den Bus schreibt (Loxone &rarr; KNX),
        aufgelöst über die Strukturdatei des Miniservers, mit Prüfung und den letzten Werten.
        Nach Änderungen in Loxone Config „Struktur neu laden“.
      </div>
      <div class="map-toolbar">
        <input type="text" id="map-search" data-role="none" placeholder="Suche: Adresse, Bezeichnung, Raum, Baustein, UUID …" oninput="renderMappings()">
        <select id="map-filter" data-role="none" onchange="renderMappings()">
          <option value="all">Alle</option>
          <option value="problems">Nur Probleme</option>
          <option value="in">Nur KNX &rarr; Loxone</option>
          <option value="out">Nur Loxone &rarr; KNX</option>
        </select>
        <button class="btn btn-secondary btn-sm" onclick="loadMappings(true)">Struktur neu laden</button>
        <button class="btn btn-secondary btn-sm" onclick="exportMappingsCsv()">CSV exportieren</button>
        <button class="btn btn-secondary btn-sm" onclick="window.print()">Drucken</button>
      </div>
      <div id="map-summary" class="hint" style="margin-bottom:10px">laedt ...</div>
      <div style="overflow-x:auto">
        <table class="ga-table map-table">
          <thead><tr><th>Adresse</th><th>Bezeichnung</th><th>KNX &rarr; Loxone</th><th>Loxone &rarr; KNX</th></tr></thead>
          <tbody id="map-tbody"></tbody>
        </table>
      </div>
    </div>
  </section>

  <section id="page-status" class="page">
    <h2>Status</h2>
    <div class="card">
      <div class="card-title">Gesamtzustand (Heartbeat)</div>
      <div class="status-bar"><span class="status-dot" id="dot-health"></span><span id="txt-health">...</span></div>
      <div class="hint" id="health-detail"></div>
      <div class="health-reasons" id="health-reasons"></div>
    </div>
    <div class="card">
      <div class="card-title-row">
        <div class="card-title">KNX-Verbindung</div>
        <button class="btn btn-secondary btn-sm" onclick="checkTunnels()">Tunnel jetzt prüfen</button>
      </div>
      <div class="hint" id="knxgw-info">laedt ...</div>
      <div class="health-reasons" id="knxgw-warn"></div>
      <div style="overflow-x:auto; margin-top:10px">
        <table class="ga-table">
          <thead><tr><th>Tunneladresse</th><th>Belegung</th></tr></thead>
          <tbody id="knxgw-tunnels"><tr><td colspan="2" class="hint">noch nicht geprüft</td></tr></tbody>
        </table>
      </div>
      <div class="card-title" style="margin-top:16px; font-size:13px">KNX-Wächter: letzte Eingriffe</div>
      <div class="hint">Die Bridge startet knx-mqtt nur, wenn die Schnittstelle antwortet und ein Tunnel frei ist, sonst wartet sie (30 s, 1 min, 2 min, dann alle 5 min).</div>
      <div id="knxgw-actions" class="map-live" style="margin-top:6px">keine</div>
    </div>
    <div class="card">
      <div class="card-title">Letzte Störungen</div>
      <div class="hint">Beginn, Dauer und Grund der letzten 20 Störungen. Bleibt auch über ein Plugin-Update und einen Neustart der Bridge erhalten, nicht über einen Neustart des LoxBerry.</div>
      <div style="overflow-x:auto; margin-top:10px">
        <table class="ga-table">
          <thead><tr><th>Beginn</th><th>Dauer</th><th>Grund</th><th>Zustand beim Beginn</th></tr></thead>
          <tbody id="incidents-tbody"><tr><td colspan="4" class="hint">keine Störungen seit dem letzten Neustart des LoxBerry</td></tr></tbody>
        </table>
      </div>
    </div>
    <div class="card">
      <div class="card-title">Live-Aktivitaet</div>
      <div class="hint">Letzte 50 Gruppenadressen-Ereignisse in beide Richtungen (nur konfigurierte Adressen) - aeltere Eintraege fallen automatisch raus, die Liste waechst also nie unbegrenzt.</div>
      <div style="overflow:auto; max-height:340px; margin-top:10px">
        <table class="ga-table">
          <thead><tr><th>Zeit</th><th>Richtung</th><th>Adresse</th><th>Bezeichnung</th><th>DPT</th><th>Wert</th></tr></thead>
          <tbody id="activity-tbody"><tr><td colspan="6" class="hint">noch keine Ereignisse</td></tr></tbody>
        </table>
      </div>
    </div>
    <div class="card">
      <div class="card-title-row">
        <div class="card-title">knx-mqtt (KNX-Bus &lt;-&gt; MQTT)</div>
        <span class="card-toggle" id="toggle-engine" onclick="toggleLog('engine')">Log anzeigen ▾</span>
      </div>
      <div class="status-bar"><span class="status-dot" id="dot-engine2"></span><span id="txt-engine2">...</span></div>
      <pre class="log log-hidden" id="log-engine"></pre>
    </div>
    <div class="card">
      <div class="card-title-row">
        <div class="card-title">Node-Bridge (MQTT &lt;-&gt; Loxone)</div>
        <span class="card-toggle" id="toggle-bridge" onclick="toggleLog('bridge')">Log anzeigen ▾</span>
      </div>
      <div class="status-bar"><span class="status-dot" id="dot-bridge2"></span><span id="txt-bridge2">...</span></div>
      <pre class="log log-hidden" id="log-bridge"></pre>
    </div>
    <div class="btn-group">
      <button class="btn btn-secondary" onclick="restartServices()">Beide Dienste neu starten</button>
    </div>
  </section>

  <section id="page-debug" class="page">
    <h2>Debug</h2>
    <div class="card">
      <div class="hint">UI-Version: <span id="ui-build"></span> — hilft zu pruefen, ob nach einer
        Neuinstallation tatsaechlich der neue Stand geladen wurde (Browser-Cache!).</div>
    </div>
    <div class="card">
      <div class="card-title">Web-UI-Anfragen (Browser, dieser Tab)</div>
      <div class="hint">Jede Aktion (Speichern, Test, ...) wird hier protokolliert, auch wenn kein Toast erscheint.</div>
      <pre class="log" id="log-client"></pre>
    </div>
    <div class="card">
      <div class="card-title">api.cgi (Server)</div>
      <div class="hint">Zeigt, ob eine Anfrage vom Browser ueberhaupt beim Server ankommt.</div>
      <pre class="log" id="log-api"></pre>
    </div>
  </section>

</main>
</div>
<div class="toast" id="toast"></div>

<div class="modal-backdrop" id="uuid-picker-backdrop" onclick="if(event.target===this) closeUuidPicker()">
  <div class="modal">
    <div class="card-title">Loxone-Objekt auswaehlen</div>
    <input type="text" id="uuid-picker-search" data-role="none" placeholder="Suche nach Name/Raum/Praefix ..." oninput="renderUuidPickerList()">
    <div class="modal-list" id="uuid-picker-list"></div>
    <div class="btn-group" style="margin-top:10px;margin-bottom:0">
      <button class="btn btn-secondary btn-sm" onclick="closeUuidPicker()">Abbrechen</button>
    </div>
  </div>
</div>
</div>

<script>
const API = 'api.cgi';
let GA_ROWS = [];

// Build-Marker: von Hand bei jeder relevanten Aenderung an dieser Datei
// hochzaehlen. Zeigt auf der Debug-Seite (und in der Konsole), ob nach einer
// Neuinstallation tatsaechlich der neue Stand geladen wurde - haeufigste
// Fehlerquelle beim Debuggen "aus der Ferne" ist sonst der Browser-Cache
// oder ein vergessener Reinstall.
const UI_BUILD = '2027-01-01-2';
console.log('[KNXtoLOX] index.cgi UI_BUILD=' + UI_BUILD);

// Client-seitiger Mitschnitt jeder api()/uploadForm()-Anfrage - sichtbar auf
// der Debug-Seite, auch wenn kein Toast erscheint oder die Konsole nicht
// geoeffnet ist. Ring-Puffer (max. 200 Eintraege).
const CLIENT_LOG = [];
function clientLog(line) {
  const ts = new Date().toLocaleTimeString('de-DE');
  CLIENT_LOG.push('[' + ts + '] ' + line);
  if (CLIENT_LOG.length > 200) CLIENT_LOG.shift();
  const el = document.getElementById('log-client');
  if (el) el.textContent = CLIENT_LOG.join('\n');
  console.log('[KNXtoLOX] ' + line);
}

// api() wirft NIE - liefert immer entweder die geparste JSON-Antwort oder ein
// {error:"..."} zurueck. Grund: ohne das stirbt bei einem Netzwerkfehler oder
// einer nicht-JSON-Antwort (z.B. LoxBerry-Login-Seite bei abgelaufener
// Session, oder ein Perl-Fehler mit HTML-Ausgabe) die aufrufende async-
// Funktion lautlos (unhandled promise rejection) - kein Toast, keine
// sichtbare Fehlermeldung, obwohl "eigentlich etwas passiert" waere.
async function api(action, opts) {
  opts = opts || {};
  const url = API + '?action=' + encodeURIComponent(action) + (opts.query ? '&' + new URLSearchParams(opts.query).toString() : '');
  const init = { method: opts.method || 'GET', headers: {'X-KNXtoLOX': '1'} };
  if (opts.body) { init.body = JSON.stringify(opts.body); init.headers['Content-Type'] = 'application/json'; }
  clientLog('-> ' + (init.method) + ' action=' + action + (opts.body ? ' body=' + JSON.stringify(opts.body).slice(0, 200) : ''));
  let res, text;
  try {
    res = await fetch(url, init);
    text = await res.text();
  } catch (e) {
    clientLog('<- ' + action + ': NETZWERKFEHLER ' + e.message);
    console.error('api(' + action + '): Netzwerkfehler', e);
    return { error: 'Netzwerkfehler: ' + e.message };
  }
  try {
    const data = JSON.parse(text);
    clientLog('<- ' + action + ': HTTP ' + res.status + ' ' + JSON.stringify(data).slice(0, 200));
    return data;
  } catch (e) {
    clientLog('<- ' + action + ': HTTP ' + res.status + ', KEIN JSON: ' + text.slice(0, 150));
    console.error('api(' + action + '): keine gueltige JSON-Antwort (HTTP ' + res.status + '):', text.slice(0, 500));
    return { error: 'Unerwartete Antwort vom Server (HTTP ' + res.status + ') - siehe Browser-Konsole (F12)' };
  }
}

function toast(msg, ok) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = 'toast show ' + (ok ? 'ok' : 'err');
  setTimeout(() => t.className = 'toast', 2500);
}

document.querySelectorAll('.nav-item').forEach(item => {
  item.addEventListener('click', () => {
    document.querySelectorAll('.nav-item').forEach(i => i.classList.remove('active'));
    document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
    item.classList.add('active');
    document.getElementById('page-' + item.dataset.page).classList.add('active');
    if (item.dataset.page === 'mappings') loadMappings(false);
  });
});

document.getElementById('bus_mode').addEventListener('change', (e) => {
  document.getElementById('card-gira').style.display = e.target.value === 'gira' ? '' : 'none';
  document.getElementById('card-knxd').style.display = e.target.value === 'knxd' ? '' : 'none';
});

// Eigener Toggle statt <input type=checkbox> (siehe CSS-Kommentar bei
// .kx-app .toggle) - Zustand liegt im data-checked-Attribut.
function toggleSwitch(id) { setToggled(id, !isToggled(id)); applyTlsVisibility(); }
function applyTlsVisibility() { const el = document.getElementById('tls-fields'); if (el) el.style.display = isToggled('mqtt_tls') ? '' : 'none'; }
function escHtml(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function isToggled(id) { const el = document.getElementById(id); return el && el.dataset.checked === 'true'; }
function setToggled(id, val) { const el = document.getElementById(id); if (el) el.dataset.checked = val ? 'true' : 'false'; }

// Zahl aus einem Eingabefeld; leer -> Standardwert, 0 bleibt 0
function numField(id, def) {
  const v = document.getElementById(id).value.trim();
  if (v === '') return def;
  const n = parseInt(v, 10);
  return Number.isFinite(n) ? n : def;
}

function currentConfigForm() {
  return {
    bus_mode: document.getElementById('bus_mode').value,
    gira_gateway: document.getElementById('gira_gateway').value,
    gira_port: parseInt(document.getElementById('gira_port').value || '3671', 10),
    gira_tunnel: isToggled('gira_tunnel'),
    topic_prefix: document.getElementById('topic_prefix').value || 'knx/',
    client_id: document.getElementById('client_id').value || 'loxberry-knxmqtt',
    time_addr: document.getElementById('time_addr').value.trim(),
    date_addr: document.getElementById('date_addr').value.trim(),
    loxone_msno: parseInt(document.getElementById('loxone_msno').value || '1', 10),
    mqtt_write_prefix: document.getElementById('mqtt_write_prefix').value.trim() || 'knxlox/write/',
    mqtt_tls: isToggled('mqtt_tls'),
    mqtt_tls_port: parseInt(document.getElementById('mqtt_tls_port').value || '8883', 10),
    mqtt_tls_host: document.getElementById('mqtt_tls_host').value.trim(),
    read_on_connect: isToggled('read_on_connect'),
    read_rate: numField('read_rate', 10),
    echo_window_ms: numField('echo_window_ms', 1000),
    heartbeat_uuid: document.getElementById('heartbeat_uuid').value.trim(),
    heartbeat_interval: numField('heartbeat_interval', 30),
    heartbeat_probe_addr: document.getElementById('heartbeat_probe_addr').value.trim(),
    knx_timeout: numField('knx_timeout', 300),
    knxd: {
      device: document.getElementById('knxd_device').value,
      own_addr: document.getElementById('knxd_own_addr').value,
      pool_start: document.getElementById('knxd_pool_start').value,
      pool_size: parseInt(document.getElementById('knxd_pool_size').value || '10', 10),
      cache: isToggled('knxd_cache'),
      loglevel: document.getElementById('knxd_loglevel').value,
      send_delay: parseInt(document.getElementById('knxd_send_delay').value || '0', 10),
      extra_ip_enabled: isToggled('knxd_extra_ip_enabled'),
      extra_ip: document.getElementById('knxd_extra_ip').value,
      ets_access_enabled: isToggled('knxd_ets_access_enabled'),
      ets_port: parseInt(document.getElementById('knxd_ets_port').value || '6720', 10),
      local_ip_port: parseInt(document.getElementById('knxd_local_ip_port').value || '3671', 10),
    },
  };
}

function fillConfigForm(c) {
  document.getElementById('bus_mode').value = c.bus_mode || 'gira';
  document.getElementById('bus_mode').dispatchEvent(new Event('change'));
  document.getElementById('gira_gateway').value = c.gira_gateway || '';
  document.getElementById('gira_port').value = c.gira_port || 3671;
  setToggled('gira_tunnel', c.gira_tunnel);
  document.getElementById('topic_prefix').value = c.topic_prefix || 'knx/';
  document.getElementById('client_id').value = c.client_id || 'loxberry-knxmqtt';
  document.getElementById('time_addr').value = c.time_addr || '';
  document.getElementById('date_addr').value = c.date_addr || '';
  document.getElementById('mqtt_write_prefix').value = c.mqtt_write_prefix || 'knxlox/write/';
  setToggled('read_on_connect', c.read_on_connect === undefined ? true : !!c.read_on_connect);
  const numOr = (v, d) => (v === undefined || v === null || v === '') ? d : v;
  document.getElementById('read_rate').value = numOr(c.read_rate, 10);
  document.getElementById('echo_window_ms').value = numOr(c.echo_window_ms, 1000);
  document.getElementById('heartbeat_uuid').value = c.heartbeat_uuid || '';
  document.getElementById('heartbeat_interval').value = numOr(c.heartbeat_interval, 30);
  document.getElementById('heartbeat_probe_addr').value = c.heartbeat_probe_addr || '';
  document.getElementById('knx_timeout').value = numOr(c.knx_timeout, 300);
  const k = c.knxd || {};
  document.getElementById('knxd_own_addr').value = k.own_addr || '';
  document.getElementById('knxd_pool_start').value = k.pool_start || '';
  document.getElementById('knxd_pool_size').value = k.pool_size || 10;
  setToggled('knxd_cache', k.cache);
  document.getElementById('knxd_loglevel').value = k.loglevel || 'error';
  document.getElementById('knxd_send_delay').value = k.send_delay || 0;
  setToggled('knxd_extra_ip_enabled', k.extra_ip_enabled);
  document.getElementById('knxd_extra_ip').value = k.extra_ip || '';
  setToggled('knxd_ets_access_enabled', k.ets_access_enabled);
  document.getElementById('knxd_ets_port').value = k.ets_port || 6720;
  document.getElementById('knxd_local_ip_port').value = k.local_ip_port || 3671;
  document.getElementById('mqtt-broker-info').textContent = 'MQTT-Broker (aus LoxBerry): ' + (c.mqtt_broker || 'nicht konfiguriert');
  setToggled('mqtt_tls', !!c.mqtt_tls);
  document.getElementById('mqtt_tls_port').value = c.mqtt_tls_port || 8883;
  document.getElementById('mqtt_tls_host').value = c.mqtt_tls_host || '';
  applyTlsVisibility();
  LOCAL_BROKER_HOST = (c.mqtt_broker || '').replace(/:\d+$/, '');
  if (k.device) {
    const sel = document.getElementById('knxd_device');
    if (![...sel.options].some(o => o.value === k.device)) {
      const opt = document.createElement('option'); opt.value = k.device; opt.textContent = k.device; sel.appendChild(opt);
    }
    sel.value = k.device;
  }
}

async function loadConfig() {
  const c = await api('config');
  fillConfigForm(c);
  window._loxoneMsno = c.loxone_msno;
}

async function saveConfig() {
  const body = currentConfigForm();
  const r = await api('config', { method: 'POST', body });
  toast(r.ok ? 'Gespeichert - Dienste werden neu gestartet ...' : (r.error || 'Fehler'), !!r.ok);
}

async function testKnx() {
  const r = await api('knx_test');
  toast(r.ok ? ('KNX-Ziel erreichbar (' + r.endpoint + ')') : ('KNX-Ziel nicht erreichbar (' + (r.endpoint || '') + ')'), !!r.ok);
}

async function testLox() {
  const r = await api('lox_test');
  toast(r.ok ? 'Loxone-Verbindung OK' : 'Loxone nicht erreichbar', !!r.ok);
}

async function restartServices() {
  const r = await api('bridge_restart', { method: 'POST' });
  toast(r.ok ? 'Dienste neu gestartet' : 'Fehler beim Neustart', !!r.ok);
}

async function loadMiniservers() {
  const list = await api('miniservers');
  const sel = document.getElementById('loxone_msno');
  sel.innerHTML = '';
  (list || []).forEach(ms => {
    const opt = document.createElement('option');
    opt.value = ms.msno; opt.textContent = ms.name + ' (' + ms.ipaddress + ')';
    sel.appendChild(opt);
  });
  if (window._loxoneMsno) sel.value = window._loxoneMsno;
}

async function loadKnxdDevices() {
  const devs = await api('knxd_devices');
  const sel = document.getElementById('knxd_device');
  sel.innerHTML = '';
  (devs || []).forEach(d => {
    const opt = document.createElement('option'); opt.value = d; opt.textContent = d; sel.appendChild(opt);
  });
}

// ── Gruppenadressen-Tabelle ──────────────────────────────────
// Gleiche Wahr-Werte wie bin/bridgeLogic.js toBool()
function isTrue(v) {
  if (v === true) return true;
  if (typeof v === 'number') return v !== 0;
  return ['1', 'true', 'yes', 'ja', 'on', 'ein', 'x'].includes(String(v == null ? '' : v).trim().toLowerCase());
}
const GA_OPTIONAL_FIELDS = ['read_interval', 'cyclic', 'send_on_connect'];

function gaRowHtml(row, idx) {
  row = row || {};
  const f = (k) => (row[k] || '').toString().replace(/"/g, '&quot;');
  const uuidCell = (field, nameField) =>
    '<td>' +
      '<div style="display:flex;gap:4px">' +
        '<input type="text" data-role="none" data-f="' + field + '" value="' + f(field) + '" placeholder="Loxone-UUID">' +
        '<button type="button" class="btn btn-secondary btn-sm" style="padding:6px 8px" onclick="openUuidPicker(' + idx + ',\'' + field + '\')" title="Aus Loxone-Struktur auswaehlen">Wählen</button>' +
      '</div>' +
      (row[nameField] ? '<div class="hint">' + f(nameField) + '</div>' : '') +
    '</td>';
  return '<tr data-idx="' + idx + '">' +
    '<td><input type="text" data-role="none" data-f="addr" value="' + f('addr') + '"></td>' +
    '<td><input type="text" data-role="none" data-f="dpt" list="dpt-suggestions" value="' + f('dpt') + '" placeholder="z.B. 9.001"></td>' +
    '<td><input type="text" data-role="none" data-f="label" value="' + f('label') + '"></td>' +
    uuidCell('lox_input_uuid', 'lox_input_name') +
    uuidCell('lox_output_uuid', 'lox_output_name') +
    '<td><div class="ga-opts">' +
      '<span title="Zyklische Leseanfrage (Sekunden, leer = aus)">Lesen alle s</span>' +
      '<input type="number" min="0" data-role="none" data-f="read_interval" value="' + f('read_interval') + '">' +
      '<span title="Letzten Loxone-Wert zyklisch senden (Sekunden, leer = aus)">Zyklisch alle s</span>' +
      '<input type="number" min="0" data-role="none" data-f="cyclic" value="' + f('cyclic') + '">' +
      '<span title="Loxone-Wert auch nach jeder (Re-)Verbindung senden">Bei Connect</span>' +
      '<input type="checkbox" data-role="none" data-f="send_on_connect"' + (isTrue(row.send_on_connect) ? ' checked' : '') + '>' +
    '</div></td>' +
    '<td><span class="ga-del" onclick="delGaRow(' + idx + ')">&times;</span></td>' +
    '</tr>';
}

function renderGaTable() {
  document.getElementById('ga-tbody').innerHTML = GA_ROWS.map((r, i) => gaRowHtml(r, i)).join('');
  document.getElementById('ga-summary').textContent =
    GA_ROWS.length + ' Gruppenadresse(n), ' +
    GA_ROWS.filter(r => r.lox_input_uuid).length + ' -> Loxone, ' +
    GA_ROWS.filter(r => r.lox_output_uuid).length + ' <- Loxone';
}

function addGaRow() { GA_ROWS.push({}); renderGaTable(); }
function delGaRow(idx) { GA_ROWS.splice(idx, 1); renderGaTable(); }

function collectGaRowsFromDom() {
  document.querySelectorAll('#ga-tbody tr').forEach(tr => {
    const idx = parseInt(tr.dataset.idx, 10);
    tr.querySelectorAll('[data-f]').forEach(el => {
      GA_ROWS[idx][el.dataset.f] = el.type === 'checkbox' ? (el.checked ? 'true' : '') : el.value;
    });
    // Leere optionale Felder nicht in groupaddresses.yaml schreiben
    GA_OPTIONAL_FIELDS.forEach(k => { if (GA_ROWS[idx][k] === '' || GA_ROWS[idx][k] == null) delete GA_ROWS[idx][k]; });
  });
  return GA_ROWS.filter(r => r.addr);
}

async function loadGaRows() {
  const r = await api('groupaddresses');
  GA_ROWS = r.groupaddresses || [];
  renderGaTable();
}

async function saveGaRows() {
  const rows = collectGaRowsFromDom();
  const r = await api('groupaddresses', { method: 'POST', body: { groupaddresses: rows } });
  // api.cgi startet die Node-Bridge bei Erfolg automatisch neu (sie liest
  // groupaddresses.yaml nur beim eigenen Start), daher der Hinweis hier.
  toast(r.ok ? 'Gespeichert - Bridge wird neu gestartet ...' : (r.error || 'Fehler'), !!r.ok);
  GA_ROWS = rows;
  renderGaTable();
  if (MAP_DATA) loadMappings(false);
}

// ── UUID-Picker: Loxone-Objekt fuer lox_input_uuid/lox_output_uuid waehlen ──
// Zwei getrennte Listen vom Server (siehe api.cgi action=lox_controls):
// "controls" (Steuerungs-UUID, fuer lox_input_uuid - jdev/sps/io-Kommandoziel,
// funktioniert generisch fuer jeden Control-Typ) und "states" (eine Zeile
// PRO Zustandsschluessel jeder Steuerung, z.B. "Wohnzimmer Schalter (active)",
// fuer lox_output_uuid - genau diese UUID meldet Loxones WebSocket bei
// Aenderung). Vorher wurde fuer den Ausgang nur "states.value" geraten, was
// bei einem normalen Schalter (Zustandsschluessel "active") ins Leere lief.
// Beide Listen werden einmal geladen und im Speicher behalten (LoxAPP3.json
// aendert sich nicht waehrend einer Sitzung) - Filterung passiert rein
// clientseitig per Freitext, bewusst OHNE festen Typ-Filter.
let UUID_PICKER_CONTROLS = null;
let UUID_PICKER_STATES = null;
let UUID_PICKER_TARGET = null; // { idx, field }
let UUID_PICKER_FILTERED = [];

async function openUuidPicker(idx, field) {
  UUID_PICKER_TARGET = { idx, field };
  document.getElementById('uuid-picker-backdrop').classList.add('show');
  document.getElementById('uuid-picker-search').value = '';
  if (!UUID_PICKER_CONTROLS) {
    const r = await api('lox_controls');
    if (r.error) { toast(r.error, false); UUID_PICKER_CONTROLS = []; UUID_PICKER_STATES = []; }
    else { UUID_PICKER_CONTROLS = r.controls || []; UUID_PICKER_STATES = r.states || []; }
  }
  renderUuidPickerList();
}

function closeUuidPicker() {
  document.getElementById('uuid-picker-backdrop').classList.remove('show');
}

function renderUuidPickerList() {
  const q = (document.getElementById('uuid-picker-search').value || '').toLowerCase();
  const isOutput = UUID_PICKER_TARGET && UUID_PICKER_TARGET.field === 'lox_output_uuid';
  const source = isOutput ? UUID_PICKER_STATES : UUID_PICKER_CONTROLS;
  UUID_PICKER_FILTERED = (source || []).filter(c =>
    !q || (c.name + ' ' + c.room + ' ' + c.type).toLowerCase().includes(q)
  );
  const list = document.getElementById('uuid-picker-list');
  list.innerHTML = UUID_PICKER_FILTERED.slice(0, 200).map((c, i) =>
    '<div class="modal-item" onclick="pickUuidControl(' + i + ')">' +
      '<div class="name">' + c.name.replace(/</g, '&lt;') + '</div>' +
      '<div class="meta">' + (c.room ? c.room + ' - ' : '') + c.type + '</div>' +
    '</div>'
  ).join('') || '<div class="hint">keine Treffer</div>';
}

function pickUuidControl(i) {
  const c = UUID_PICKER_FILTERED[i];
  if (!c || !UUID_PICKER_TARGET) return;
  collectGaRowsFromDom(); // unsaved Eingaben in anderen Zeilen/Feldern nicht verlieren
  const { idx, field } = UUID_PICKER_TARGET;
  const isOutput = field === 'lox_output_uuid';
  GA_ROWS[idx][field] = c.uuid;
  GA_ROWS[idx][isOutput ? 'lox_output_name' : 'lox_input_name'] = c.name;
  renderGaTable();
  closeUuidPicker();
}

// ── Konfiguration sichern & wiederherstellen ─────────────────────
// Reine Frontend-Funktionen nach dem Muster von MiraiPanel: exportConfig()
// buendelt Bus-/MQTT-Einstellungen UND die Gruppenadressen-Tabelle in einer
// Datei, importConfig() schickt beides an dieselben "config"/
// "groupaddresses"-Endpunkte, die auch die normalen Speichern-Buttons
// verwenden - kein eigener Backend-Code noetig.
async function exportConfig() {
  const settings = await api('config');
  const ga = await api('groupaddresses');
  const bundle = { settings, groupaddresses: ga.groupaddresses || [] };
  const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const stamp = new Date().toISOString().slice(0, 10);
  const a = document.createElement('a');
  a.href = url;
  a.download = `knxtolox-config_${stamp}.json`;
  a.click();
  URL.revokeObjectURL(url);
  toast('Konfiguration exportiert', true);
}

async function importConfig(file) {
  if (!file) return;
  let bundle;
  try {
    bundle = JSON.parse(await file.text());
  } catch (e) {
    toast('Datei ist kein gueltiges JSON', false);
    return;
  }
  if (typeof bundle.settings !== 'object' || !Array.isArray(bundle.groupaddresses)) {
    toast('Datei sieht nicht wie eine KNXtoLOX-Konfiguration aus', false);
    return;
  }
  if (!confirm(`Aktuelle Konfiguration durch die importierte Datei ersetzen (${bundle.groupaddresses.length} Gruppenadresse(n))? Das kann nicht rueckgaengig gemacht werden.`)) {
    return;
  }
  const r1 = await api('config', { method: 'POST', body: bundle.settings });
  const r2 = await api('groupaddresses', { method: 'POST', body: { groupaddresses: bundle.groupaddresses } });
  if (!r1.ok || !r2.ok) {
    toast('Import teilweise fehlgeschlagen: ' + (r1.error || r2.error || 'unbekannter Fehler'), false);
    return;
  }
  await loadConfig();
  await loadGaRows();
  toast('Konfiguration importiert - starte Dienste neu ...', true);
  await api('bridge_restart', { method: 'POST' });
}

async function uploadForm(action, fd) {
  clientLog('-> POST (multipart) action=' + action);
  let res, text;
  try {
    res = await fetch(API + '?action=' + encodeURIComponent(action), { method: 'POST', headers: {'X-KNXtoLOX': '1'}, body: fd });
    text = await res.text();
  } catch (e) {
    clientLog('<- ' + action + ': NETZWERKFEHLER ' + e.message);
    console.error('uploadForm(' + action + '): Netzwerkfehler', e);
    return { error: 'Netzwerkfehler: ' + e.message };
  }
  try {
    const data = JSON.parse(text);
    clientLog('<- ' + action + ': HTTP ' + res.status + ' ' + JSON.stringify(data).slice(0, 200));
    return data;
  } catch (e) {
    clientLog('<- ' + action + ': HTTP ' + res.status + ', KEIN JSON: ' + text.slice(0, 150));
    console.error('uploadForm(' + action + '): keine gueltige JSON-Antwort (HTTP ' + res.status + '):', text.slice(0, 500));
    return { error: 'Unerwartete Antwort vom Server (HTTP ' + res.status + ') - siehe Browser-Konsole (F12)' };
  }
}

async function importCsv() {
  const fh = document.getElementById('csv_file').files[0];
  if (!fh) { toast('Keine Datei ausgewaehlt', false); return; }
  const fd = new FormData(); fd.append('csv_file', fh);
  const r = await uploadForm('import_csv', fd);
  toast(r.ok ? (r.imported + ' Gruppenadresse(n) importiert') : (r.error || 'Fehler'), !!r.ok);
  if (r.ok) { GA_ROWS = r.groupaddresses; renderGaTable(); }
}

async function importEts() {
  const fh = document.getElementById('knxproj_file').files[0];
  if (!fh) { toast('Keine Datei ausgewaehlt', false); return; }
  const fd = new FormData();
  fd.append('knxproj_file', fh);
  fd.append('knxproj_password', document.getElementById('knxproj_password').value || '');
  const r = await uploadForm('import_ets', fd);
  document.getElementById('ets-status').textContent = r.ok ? (r.imported + ' Gruppenadresse(n) importiert') : (r.error || 'Fehler');
  toast(r.ok ? 'ETS-Import erfolgreich' : (r.error || 'Fehler'), !!r.ok);
  if (r.ok) { GA_ROWS = r.groupaddresses; renderGaTable(); }
}

// ── Status ────────────────────────────────────────────────────
const SERVICE_LABELS = {
  engine: 'knx-mqtt (KNX-Bus <-> MQTT)',
  bridge: 'Node-Bridge (MQTT <-> Loxone)',
};

function applyServiceStatus(prefix, s) {
  const ok = !!s.running;
  document.querySelectorAll('#dot-' + prefix + ', #dot-' + prefix + '2').forEach(el => el.className = 'status-dot ' + (ok ? 'ok' : 'err'));
  const txt = (ok ? 'aktiv' : 'inaktiv') + (s.pid ? ' (PID ' + s.pid + ')' : '');
  const t1 = document.getElementById('txt-' + prefix); if (t1) t1.textContent = SERVICE_LABELS[prefix] + ': ' + txt;
  const t2 = document.getElementById('txt-' + prefix + '2'); if (t2) t2.textContent = txt;
  const log = document.getElementById('log-' + (prefix === 'engine' ? 'engine' : 'bridge'));
  if (log && s.log !== undefined) log.textContent = s.log;
}

// Rohlogs sind standardmaessig eingeklappt (nur Status-Dot + Zusammenfassung
// sichtbar) - die Live-Aktivitaet-Tabelle deckt den Alltagsfall ("laeuft
// meine Gruppenadresse durch?") ab, der Rohlog wird nur fuer echtes
// Debugging gebraucht. Zustand bleibt rein clientseitig (kein Reload noetig,
// pollStatus() aendert nur den Textinhalt, nie die log-hidden-Klasse).
function toggleLog(name) {
  const pre = document.getElementById('log-' + name);
  const btn = document.getElementById('toggle-' + name);
  if (!pre || !btn) return;
  const show = pre.classList.toggle('log-hidden') === false;
  btn.textContent = show ? 'Log verbergen ▴' : 'Log anzeigen ▾';
}

function renderIncidents(list) {
  const tb = document.getElementById('incidents-tbody');
  if (!tb) return;
  if (!list || !list.length) { tb.innerHTML = '<tr><td colspan="4" class="hint">keine Störungen seit dem letzten Neustart des LoxBerry</td></tr>'; return; }
  const dur = s => s < 90 ? s + ' s' : s < 5400 ? Math.round(s / 60) + ' min' : (s / 3600).toFixed(1) + ' h';
  tb.innerHTML = list.map(i => {
    const d = i.detail || {};
    const state = [
      'letztes KNX-Telegramm ' + (d.last_knx_rx ? d.last_knx_rx.slice(11) + (d.last_knx_addr ? ' von ' + d.last_knx_addr : '') : 'keines'),
      'MQTT ' + (d.mqtt === false ? 'getrennt' : 'ok'),
      'Loxone ' + (d.lox === false ? 'getrennt' : d.lox_states === false ? 'ohne Zustände' : 'ok'),
      'knx-mqtt ' + (d.knx_service || '?'),
    ].join(' · ');
    return '<tr>' +
      '<td class="mono">' + escHtml(i.start) + '</td>' +
      '<td class="mono">' + (i.end ? escHtml(dur(i.duration_s)) + (i.ended_by ? ' <span class="hint">(' + escHtml(i.ended_by) + ')</span>' : '') : '<b style="color:var(--danger)">läuft seit ' + escHtml(dur(i.duration_s)) + '</b>') + '</td>' +
      '<td>' + escHtml((i.reasons || []).join(', ')) + '</td>' +
      '<td class="map-sub">' + escHtml(state) + '</td>' +
    '</tr>';
  }).join('');
}

// ── KNX-Verbindung (KNX-Waechter der Bridge) ──────────────────────────────
function renderKnxGateway(sv, fresh) {
  const info = document.getElementById('knxgw-info');
  const warn = document.getElementById('knxgw-warn');
  const tb = document.getElementById('knxgw-tunnels');
  const acts = document.getElementById('knxgw-actions');
  if (!info) return;
  if (!sv) { info.textContent = 'Keine Daten (Bridge läuft nicht oder ist älter als v0.3.11).'; return; }
  if (!sv.gateway_checks) {
    info.textContent = 'knxd-Modus: keine Prüfung einer KNX/IP-Schnittstelle.';
    tb.innerHTML = '<tr><td colspan="2" class="hint">-</td></tr>';
  } else {
    // juengeren Stand zeigen: manuelle Pruefung oder periodische der Bridge
    const t = (fresh && (!sv.tunnels || (fresh.ts || '') >= (sv.tunnels.ts || ''))) ? fresh : sv.tunnels;
    if (!t) {
      info.textContent = 'Schnittstelle ' + (sv.endpoint || '?') + ' - Tunnelbelegung wird kurz nach dem Start der Bridge ermittelt.';
    } else if (!t.reachable) {
      info.innerHTML = '<b style="color:var(--danger)">Schnittstelle ' + escHtml(sv.endpoint) + ' antwortet nicht</b> (Stand ' + escHtml(t.ts || '') + ')';
      tb.innerHTML = '<tr><td colspan="2" class="hint">-</td></tr>';
    } else {
      info.textContent = (t.name || 'KNX/IP-Schnittstelle') + ' · ' + sv.endpoint + ' · physikalische Adresse ' + (t.ia || '?') + ' · Stand ' + (t.ts || '');
      const conf = t.configured;
      const free = (t.free || []).slice();
      const used = t.used || [];
      let rows;
      if (conf && conf.length) {
        rows = conf.map(a => {
          const i = free.indexOf(a);
          if (i >= 0) { free.splice(i, 1); return [a, '<span class="pill ok">frei</span>']; }
          const onlyOne = used.length === 1;
          return [a, '<span class="pill warn">belegt</span>' + (onlyOne ? '<span class="map-sub">vermutlich knx-mqtt</span>' : '<span class="map-sub">knx-mqtt, ETS oder anderes Programm</span>')];
        });
      } else {
        rows = (t.free || []).map(a => [a, '<span class="pill ok">frei</span>']);
        if (!rows.length) rows = [['-', 'kein freier Tunnel; eingerichtete Adressen nicht lesbar']];
      }
      tb.innerHTML = rows.map(r => '<tr><td class="mono">' + escHtml(r[0]) + '</td><td>' + r[1] + '</td></tr>').join('');
      warn.textContent = t.factory_default
        ? 'Alle Tunnel haben dieselbe Adresse (' + conf[0] + '): nur EIN Tunnel nutzbar. Die Schnittstelle mit der ETS in Betrieb nehmen und jedem Tunnel eine eigene freie Adresse geben.'
        : (conf && !(t.free || []).length ? 'Kein Tunnel frei - die ETS oder ein anderes Programm belegt alle Tunnel.' : '');
    }
  }
  const a = sv.actions || [];
  acts.innerHTML = a.length
    ? a.slice(0, 8).map(x => escHtml(x.ts) + ' · ' + escHtml(x.text)).join('<br>') + (sv.next_attempt ? '<br><b>Nächste Prüfung: ' + escHtml(sv.next_attempt) + '</b>' : '')
    : 'keine - knx-mqtt lief durchgehend';
}
let KNXGW_SV = null;
let KNXGW_FRESH = null;
async function checkTunnels() {
  document.getElementById('knxgw-info').textContent = 'Schnittstelle wird abgefragt ...';
  const r = await api('knx_tunnels', { method: 'POST' });
  if (r.error || !r.status) { toast(r.error || 'Abfrage fehlgeschlagen', false); renderKnxGateway(KNXGW_SV); return; }
  const st = r.status;
  const now = new Date();
  const p2 = n => String(n).padStart(2, '0');
  const fresh = {
    ts: now.getFullYear() + '-' + p2(now.getMonth() + 1) + '-' + p2(now.getDate()) + ' ' + p2(now.getHours()) + ':' + p2(now.getMinutes()) + ':' + p2(now.getSeconds()),
    reachable: st.reachable, name: st.name, ia: st.ia, configured: st.configured || null,
    free: st.free || [], used: st.used || null, factory_default: !!st.factoryDefault,
  };
  KNXGW_FRESH = fresh;
  renderKnxGateway(KNXGW_SV || { gateway_checks: true, endpoint: st.host + ':' + st.port, actions: [] }, fresh);
  toast(st.reachable ? 'Schnittstelle geprüft' : 'Schnittstelle antwortet nicht', !!st.reachable);
}

function applyHealth(h, bridgeRunning) {
  renderIncidents(h && h.incidents);
  const dots = document.querySelectorAll('#dot-health, #dot-health0');
  const t0 = document.getElementById('txt-health0');
  const t1 = document.getElementById('txt-health');
  const det = document.getElementById('health-detail');
  const rs = document.getElementById('health-reasons');
  let cls, txt;
  if (!h || !bridgeRunning) { cls = 'err'; txt = bridgeRunning ? 'noch keine Daten (erste Pruefung nach dem Intervall)' : 'Bridge laeuft nicht'; }
  else if (h.ok) { cls = 'ok'; txt = 'ok'; }
  else { cls = 'err'; txt = 'gestoert'; }
  dots.forEach(el => el.className = 'status-dot ' + cls);
  if (t0) t0.textContent = 'Gesamtzustand: ' + txt;
  if (t1) t1.textContent = txt + (h && h.ts ? ' (Stand ' + h.ts + ')' : '');
  if (det) det.textContent = h ? (
    'Letztes KNX-Telegramm: ' + (h.last_knx_rx ? h.last_knx_rx + (h.last_knx_addr ? ' von ' + h.last_knx_addr : '') : 'noch keines') +
    ' | Pruefadresse: ' + (h.probe_addr || 'keine') +
    ' | KNX-Timeout: ' + (h.knx_timeout ? h.knx_timeout + ' s' : 'aus') +
    ' | Zaehler: ' + (h.heartbeat_uuid ? h.heartbeat_counter : 'kein virtueller Eingang konfiguriert')
  ) : '';
  if (rs) rs.textContent = h && !h.ok && h.reasons ? h.reasons.join(' · ') : '';
}

function renderActivity(events) {
  const tbody = document.getElementById('activity-tbody');
  if (!tbody) return;
  if (!events || events.length === 0) {
    tbody.innerHTML = '<tr><td colspan="6" class="hint">noch keine Ereignisse</td></tr>';
    return;
  }
  const esc = s => String(s == null ? '' : s).replace(/</g, '&lt;').replace(/>/g, '&gt;');
  // dir-Klasse fuers Badge-CSS (siehe .dir-badge.*) getrennt vom reinen
  // Anzeigetext, damit jede Richtung farblich auf einen Blick unterscheidbar
  // ist statt nur als Fliesstext (bisher auf dunklem Grund schwer lesbar).
  const DIRS = {
    'knx->lox':  { cls: 'knx-lox',  txt: 'KNX -&gt; Lox' },
    'lox->knx':  { cls: 'lox-knx',  txt: 'Lox -&gt; KNX' },
    'zeitgeber': { cls: 'zeitgeber', txt: 'Zeitgeber -&gt; KNX' },
    'mqtt->knx': { cls: 'mqtt-knx', txt: 'MQTT -&gt; KNX' },
    'zyklisch':  { cls: 'zyklisch', txt: 'Zyklisch -&gt; KNX' },
  };
  tbody.innerHTML = events.map(ev => {
    // ev.ts kommt von bin/bridge.js bereits als lokale "YYYY-MM-DD HH:MM:SS"-
    // Zeichenkette (kein UTC/ISO mehr) - hier nur noch durchreichen.
    const time = ev.ts || '';
    const d = DIRS[ev.direction] || { cls: '', txt: esc(ev.direction) };
    return '<tr>' +
      '<td class="mono">' + esc(time) + '</td>' +
      '<td><span class="dir-badge ' + d.cls + '">' + d.txt + '</span></td>' +
      '<td class="mono">' + esc(ev.addr) + '</td>' +
      '<td>' + esc(ev.label) + '</td>' +
      '<td>' + esc(ev.dpt) + '</td>' +
      '<td class="mono">' + esc(ev.value) + '</td>' +
    '</tr>';
  }).join('');
}

async function pollStatus() {
  const e = await api('engine_status');
  if (!e.error) applyServiceStatus('engine', e);
  const b = await api('bridge_status');
  if (!b.error) { applyServiceStatus('bridge', b); applyHealth(b.health, !!b.running); KNXGW_SV = b.supervisor || null; renderKnxGateway(KNXGW_SV, KNXGW_FRESH); }
  const l = await api('api_log');
  const el = document.getElementById('log-api');
  if (el && l.log !== undefined) el.textContent = l.log;
  const a = await api('knx_activity');
  if (!a.error) renderActivity(a.activity);
  if (document.getElementById('page-mappings').classList.contains('active') && MAP_DATA) {
    const lv = await api('live_values');
    if (!lv.error) { MAP_LIVE = lv.live || {}; renderMappings(); }
  }
}

// ── Seite "Zuordnungen" ──────────────────────────────────────────────────────
// Struktur (gross) nur beim Oeffnen bzw. "Struktur neu laden" aufloesen
// (action=mappings), Live-Werte (klein) im Status-Takt (action=live_values).
let MAP_DATA = null;
let MAP_LIVE = null;

// Status -> [Klasse, Kurztext, Erklaerung]
const MAP_STATUS = {
  in: {
    ok:         ['ok',   'ok', 'Steuerung im Miniserver gefunden.'],
    unknown:    ['warn', 'nicht in Struktur', 'Kein visualisiertes Objekt mit dieser UUID. Bei einem virtuellen Eingang ohne Visualisierung ist das normal - prüfen, ob unter „an Loxone“ Werte ankommen und in Loxone wirken. Sonst: Baustein gelöscht oder neu angelegt, neu zuordnen.'],
    state_uuid: ['warn', 'Zustand statt Steuerung', 'Als Ziel ist die UUID eines Zustands eingetragen, nicht die der Steuerung - Befehle wirken so in der Regel nicht. Im UUID-Picker beim Eingang die Steuerung wählen.'],
    nostruct:   ['off',  'Struktur fehlt', 'Strukturdatei des Miniservers nicht verfügbar - Prüfung nicht möglich.'],
  },
  out: {
    ok:           ['ok',  'ok', 'Zustand im Miniserver gefunden.'],
    missing:      ['err', 'fehlt im Miniserver', 'Diese UUID gibt es im Miniserver nicht (mehr) - Baustein gelöscht oder neu angelegt. Es kommen keine Änderungen mehr. Neu zuordnen.'],
    control_uuid: ['err', 'Steuerung statt Zustand', 'Eingetragen ist die UUID der Steuerung, nicht eines Zustands - die meldet der Miniserver nie. Im UUID-Picker beim Ausgang den Zustand (z.B. active) wählen.'],
    nostruct:     ['off', 'Struktur fehlt', 'Strukturdatei des Miniservers nicht verfügbar - Prüfung nicht möglich.'],
  },
};

async function loadMappings(refresh) {
  const sum = document.getElementById('map-summary');
  sum.textContent = refresh ? 'Strukturdatei wird neu geladen ...' : 'laedt ...';
  const r = await api('mappings', refresh ? { query: { refresh: '1' } } : {});
  if (r.error) { sum.textContent = r.error; return; }
  MAP_DATA = r;
  MAP_LIVE = null;
  renderMappings();
  if (refresh) toast(r.structure ? 'Struktur neu geladen' : 'Strukturdatei nicht erreichbar', !!r.structure);
}

function mapLive(kind, key, fallback) {
  if (MAP_LIVE && MAP_LIVE[kind] && MAP_LIVE[kind][key]) return MAP_LIVE[kind][key];
  return fallback || null;
}

function mapRowProblem(r) {
  const bad = (side, st) => st && MAP_STATUS[side][st] && MAP_STATUS[side][st][0] !== 'ok';
  return bad('in', r.input && r.input.status) || bad('out', r.output && r.output.status);
}

function mapRoom(r) {
  return (r.output && r.output.room) || (r.input && r.input.room) || '';
}

function mapSideHtml(side, o, liveKind, liveLabel) {
  if (!o) return '<span class="map-sub">–</span>';
  const st = MAP_STATUS[side][o.status] || ['off', o.status, ''];
  const name = o.name ? escHtml(o.name) + (o.key ? ' <span class="map-sub">(' + escHtml(o.key) + ')</span>' : '') : '<span class="map-sub">unbekannt</span>';
  const where = [o.room, o.cat, o.type].filter(Boolean).map(escHtml).join(' · ');
  const saved = o.saved_name || '';
  const current = o.name ? (o.key ? o.name + ' (' + o.key + ')' : o.name) : '';
  const renamed = o.status === 'ok' && saved && current && saved !== current
    ? '<div class="map-sub">beim Zuordnen hieß er: ' + escHtml(saved) + '</div>' : '';
  const lv = mapLive(liveKind, o.uuid, o.last);
  return '<span class="pill ' + st[0] + '" title="' + escHtml(st[2]) + '">' + escHtml(st[1]) + '</span>' + name +
    (where ? '<div class="map-sub">' + where + '</div>' : '') + renamed +
    '<div class="map-sub mono" title="UUID">' + escHtml(o.uuid) + '</div>' +
    '<div class="map-live">' + liveLabel + ': ' + (lv ? '<b>' + escHtml(lv.v) + '</b> · ' + escHtml(lv.ts) : 'noch nichts seit dem Start der Bridge') + '</div>';
}

function renderMappings() {
  const tbody = document.getElementById('map-tbody');
  const sum = document.getElementById('map-summary');
  if (!MAP_DATA) return;
  const rows = MAP_DATA.rows || [];
  const q = (document.getElementById('map-search').value || '').toLowerCase().trim();
  const filter = document.getElementById('map-filter').value;

  let nOk = 0, nProb = 0;
  rows.forEach(r => { if (mapRowProblem(r)) nProb++; else if (r.input || r.output) nOk++; });
  const age = MAP_DATA.structure_age_s;
  sum.innerHTML = rows.length + ' Gruppenadresse(n): ' + nOk + ' in Ordnung, ' +
    (nProb ? '<b style="color:var(--danger)">' + nProb + ' mit Hinweis/Fehler</b>' : '0 mit Hinweis/Fehler') +
    ' · Strukturdatei: ' + (MAP_DATA.structure
      ? 'Stand Miniserver ' + escHtml(MAP_DATA.structure_modified || '?') + (age != null ? ', vor ' + Math.round(age / 60) + ' min geladen' : '')
      : '<b style="color:var(--danger)">nicht erreichbar</b>');

  const hay = r => [r.addr, r.label, r.dpt,
    r.input && [r.input.name, r.input.room, r.input.cat, r.input.uuid, r.input.saved_name].join(' '),
    r.output && [r.output.name, r.output.key, r.output.room, r.output.cat, r.output.uuid, r.output.saved_name].join(' ')
  ].join(' ').toLowerCase();
  const list = rows.filter(r =>
    (!q || hay(r).includes(q)) &&
    (filter === 'all' || (filter === 'problems' && mapRowProblem(r)) || (filter === 'in' && r.input) || (filter === 'out' && r.output))
  ).sort((a, b) => (mapRoom(a) || '~').localeCompare(mapRoom(b) || '~', 'de') || a.addr.localeCompare(b.addr, 'de', { numeric: true }));

  let lastRoom = null, html = '';
  for (const r of list) {
    const room = mapRoom(r) || 'ohne Raum / nicht zugeordnet';
    if (room !== lastRoom) { html += '<tr class="map-room"><td colspan="4">' + escHtml(room) + '</td></tr>'; lastRoom = room; }
    const kin = mapLive('knx', r.addr, r.knx_last);
    const kout = mapLive('knxout', r.addr, r.knxout_last);
    const chips = [
      r.read_interval ? 'Lesen alle ' + r.read_interval + ' s' : '',
      r.cyclic ? 'Zyklisch alle ' + r.cyclic + ' s' : '',
      isTrue(r.send_on_connect) ? 'Bei Connect' : '',
    ].filter(Boolean).map(c => '<span class="chip">' + escHtml(c) + '</span>').join('');
    html += '<tr>' +
      '<td class="mono">' + escHtml(r.addr) + '<div class="map-sub">DPT ' + escHtml(r.dpt || '?') + '</div></td>' +
      '<td>' + escHtml(r.label) + (chips ? '<div>' + chips + '</div>' : '') +
        (kin ? '<div class="map-live">vom Bus: <b>' + escHtml(kin.v) + '</b> · ' + escHtml(kin.ts) + '</div>' : '') +
        (kout ? '<div class="map-live">auf den Bus: <b>' + escHtml(kout.v) + '</b> · ' + escHtml(kout.ts) + '</div>' : '') + '</td>' +
      '<td>' + mapSideHtml('in', r.input, 'cmd', 'an Loxone') + '</td>' +
      '<td>' + mapSideHtml('out', r.output, 'lox', 'Loxone meldete') + '</td>' +
      '</tr>';
  }
  tbody.innerHTML = html || '<tr><td colspan="4" class="hint">keine Treffer</td></tr>';
}

function exportMappingsCsv() {
  if (!MAP_DATA) return;
  const cell = v => '"' + String(v == null ? '' : v).replace(/"/g, '""') + '"';
  const side = (o, s) => o ? [o.room, o.name, o.key || '', (MAP_STATUS[s][o.status] || [, o.status])[1], o.uuid] : ['', '', '', '', ''];
  const lines = [['Adresse', 'DPT', 'Bezeichnung',
    'KNX->Loxone Raum', 'KNX->Loxone Baustein', '', 'KNX->Loxone Pruefung', 'KNX->Loxone UUID',
    'Loxone->KNX Raum', 'Loxone->KNX Baustein', 'Loxone->KNX Zustand', 'Loxone->KNX Pruefung', 'Loxone->KNX UUID',
    'Lesen (s)', 'Zyklisch (s)', 'Bei Connect']];
  const rows = (MAP_DATA.rows || []).slice().sort((a, b) => (mapRoom(a) || '~').localeCompare(mapRoom(b) || '~', 'de') || a.addr.localeCompare(b.addr, 'de', { numeric: true }));
  for (const r of rows) {
    lines.push([r.addr, r.dpt, r.label, ...side(r.input, 'in'), ...side(r.output, 'out'),
      r.read_interval, r.cyclic, isTrue(r.send_on_connect) ? 'ja' : '']);
  }
  const csv = '\ufeff' + lines.map(l => l.map(cell).join(';')).join('\r\n');
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = 'knxtolox-zuordnungen_' + new Date().toISOString().slice(0, 10) + '.csv';
  a.click();
  URL.revokeObjectURL(url);
}

async function step(name, fn) {
  try { await fn(); }
  catch (e) {
    console.error('init-Schritt "' + name + '" fehlgeschlagen:', e);
    toast('Fehler beim Laden (' + name + '): ' + e.message, false);
  }
}

// ── MQTT über TLS (wie MiraiBase/abfallio) ──────────────────────────────────
let LOCAL_BROKER_HOST = '';
async function loadCaInfo() {
  const r = await api('mqtt_ca_info');
  const el = document.getElementById('ca-info');
  document.getElementById('btn-ca-remove').style.display = r && r.info ? '' : 'none';
  if (!r || !r.info) { el.textContent = 'Kein Zertifikat hochgeladen (es gelten die öffentlichen Zertifizierungsstellen).'; return; }
  const i = r.info;
  el.innerHTML = '<strong>' + escHtml(i.subject) + '</strong>' + (i.is_ca ? ' (Zertifizierungsstelle)' : (i.self_signed ? ' (selbst ausgestellt)' : ', ausgestellt von ' + escHtml(i.issuer))) +
    '<br>gültig für: <span class="mono">' + escHtml((i.names || []).join(', ') || '-') + '</span><br>gültig bis: ' + escHtml(i.valid_to) + (i.expired ? ' <span class="badge">abgelaufen</span>' : '');
}
async function uploadCa(input) {
  const f = input.files && input.files[0];
  input.value = '';
  if (!f) return;
  if (f.size > 65536) { toast('Datei zu groß - das ist kein Zertifikat', false); return; }
  const fd = new FormData();
  fd.append('ca', f);
  fd.append('host', document.getElementById('mqtt_tls_host').value.trim() || LOCAL_BROKER_HOST);
  clientLog('-> POST action=mqtt_ca_upload (' + f.name + ')');
  let r;
  try { r = await (await fetch(API + '?action=mqtt_ca_upload', { method: 'POST', headers: {'X-KNXtoLOX': '1'}, body: fd })).json(); }
  catch (e) { r = { success: false, code: 'upload_failed' }; }
  if (!r.success) { toast({ too_large: 'Datei zu groß', not_a_certificate: 'Die Datei enthält kein Zertifikat (.crt/.pem erwartet)' }[r.code] || 'Hochladen fehlgeschlagen', false); return; }
  if (r.suggested_host && !document.getElementById('mqtt_tls_host').value) {
    document.getElementById('mqtt_tls_host').value = r.suggested_host;
    toast('Zertifikat gespeichert. Es ist auf „' + r.suggested_host + '“ ausgestellt - als Broker-Adresse eingetragen, bitte speichern.', true);
  } else toast('Zertifikat gespeichert - jetzt speichern und Verbindung testen', true);
  loadCaInfo();
}
async function removeCa() {
  if (!confirm('Hochgeladenes Zertifikat entfernen?')) return;
  const r = await api('mqtt_ca_remove', { method: 'POST', body: {} });
  toast(r.success ? 'Zertifikat entfernt - bitte speichern' : 'Fehler', !!r.success);
  loadCaInfo();
}
const MQTT_TEST_TEXT = {
  tls_untrusted: 'Das Zertifikat des Brokers ist nicht vertrauenswürdig. Das passende Broker- bzw. CA-Zertifikat hochladen.',
  tls_name: 'Das Zertifikat des Brokers ist auf eine andere Adresse ausgestellt als den eingetragenen Host - die Adresse aus dem Zertifikat als "Broker-Adresse laut Zertifikat" eintragen.',
  tls_expired: 'Das Zertifikat des Brokers ist abgelaufen oder noch nicht gültig (auch die Uhrzeit des LoxBerry prüfen).',
  tls_on_plain_port: 'Unter diesem Port antwortet der Broker unverschlüsselt. TLS-Port prüfen (meist 8883).',
  plain_on_tls_port: 'Der Broker hat die Verbindung sofort beendet - vermutlich ist das ein TLS-Port. TLS einschalten.',
  auth: 'Der Broker hat Benutzername oder Passwort abgelehnt.',
  refused: 'Unter dieser Adresse und diesem Port nimmt niemand Verbindungen an.',
  unreachable: 'Der Broker-Host ist nicht erreichbar (Name oder Adresse prüfen).',
  timeout: 'Keine Antwort vom Broker (Firewall, falscher Port?).',
  ca_file: 'Das hochgeladene Zertifikat ist nicht lesbar - bitte neu hochladen.',
  other: 'Verbindung fehlgeschlagen.',
};
async function testMqtt() {
  const el = document.getElementById('mqtt-test-result');
  el.innerHTML = '<div class="hint">Teste Verbindung ...</div>';
  const r = await api('mqtt_test');
  if (r.ok) { el.innerHTML = '<div class="status-bar"><span class="status-dot ok"></span><span>Verbindung OK: ' + escHtml(r.broker) + (r.tls ? ' (verschlüsselt)' : ' (unverschlüsselt)') + '</span></div>'; return; }
  let html = '<div class="status-bar"><span class="status-dot err"></span><span>' + escHtml(MQTT_TEST_TEXT[r.kind] || MQTT_TEST_TEXT.other) + '</span></div>';
  if (r.suggested_host) html += '<div class="hint">Das Zertifikat ist auf <strong>' + escHtml(r.suggested_host) + '</strong> ausgestellt. <button class="btn btn-secondary" onclick="applyTlsHost(\'' + escHtml(r.suggested_host) + '\')">als Broker-Adresse übernehmen</button></div>';
  html += '<div class="hint mono" style="font-size:11px">' + escHtml(r.broker || '') + ' - ' + escHtml(r.message || r.error || '') + '</div>';
  el.innerHTML = html;
}
function applyTlsHost(n) { document.getElementById('mqtt_tls_host').value = n; toast('Übernommen - bitte speichern und erneut testen', true); }

(async function init() {
  document.getElementById('ui-build').textContent = UI_BUILD;
  await step('config', loadConfig);
  await step('mqtt-ca', loadCaInfo);
  await step('miniservers', loadMiniservers);
  await step('knxd_devices', loadKnxdDevices);
  await step('groupaddresses', loadGaRows);
  await step('status', pollStatus);
  setInterval(pollStatus, 5000);
})();
</script>
HTML

LoxBerry::Web::lbfooter();
