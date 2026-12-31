#!/bin/bash
# preupgrade.sh laeuft bei einem UPDATE (nicht bei der Erstinstallation) als
# User "loxberry", BEVOR LoxBerrys eigener Installer die vorherige Version
# entfernt ("purge_installation" in sbin/plugininstall.pl - loescht bei
# JEDEM Update komplett "config/plugins/<folder>/", inklusive config.yaml,
# bridge.json UND groupaddresses.yaml). Sichert alle drei an einen Ort
# ausserhalb von config/plugins/... - postroot.sh (das NACH der Neuanlage
# des Ordners laeuft) stellt sie wieder her. Gleiches Muster wie bei den
# Schwester-Plugins EaseeMQTT/froniusmqtt/MiraiPanel - hier bislang (bis
# 2026-09-18) gefehlt, dadurch gingen bei einem Update tatsaechlich alle
# Einstellungen (Gruppenadressen-Zuordnungen inklusive) verloren.
#
# Echte Parameterreihenfolge (siehe plugininstall.pl, identisch zu
# postroot.sh): $1=tempfile $2=pname $3=pfolder $4=pversion $5=lbhomedir
# $6=tempfolder
LBHOMEDIR="${5:-/opt/loxberry}"
PFOLDER="${3:-knxmqtt}"
CFGDIR="$LBHOMEDIR/config/plugins/$PFOLDER"
BACKUP_DIR="/tmp/knxmqtt-preupgrade-backup"

# Verzeichnis nur fuer loxberry lesbar (config.yaml enthaelt das
# MQTT-Passwort); ein vorher von jemand anderem angelegtes Verzeichnis wird
# verworfen.
rm -rf "$BACKUP_DIR"
install -d -m 700 "$BACKUP_DIR" || exit 0
for f in config.yaml bridge.json groupaddresses.yaml mqtt-ca.pem; do
  [ -f "$CFGDIR/$f" ] && cp -a "$CFGDIR/$f" "$BACKUP_DIR/$f"
done

exit 0
