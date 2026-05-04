#!/bin/bash
#
# disable_mqtt_auth.sh - stänger av MQTT-autentisering och återgår till
# anonymt läge. Används som rollback eller för att visa den osäkra
# baseline-versionen under demo.

set -e

cd "$(dirname "$0")/.."

if [ "$EUID" -ne 0 ]; then
  echo "Detta script kräver sudo. Kör: sudo bash scripts/disable_mqtt_auth.sh"
  exit 1
fi

AUTH_CONF_DEST="/etc/mosquitto/conf.d/fallarm-auth.conf"

echo "===================================================="
echo "  Avaktiverar MQTT-autentisering"
echo "===================================================="

echo ""
echo "[1/3] Tar bort $AUTH_CONF_DEST..."
if [ -f "$AUTH_CONF_DEST" ]; then
  rm -f "$AUTH_CONF_DEST"
  echo "      -> borttagen"
else
  echo "      -> fanns inte (redan inaktiverat)"
fi

echo ""
echo "[2/3] Startar om mosquitto-service..."
systemctl restart mosquitto
sleep 1

if ! systemctl is-active --quiet mosquitto; then
  echo ""
  echo "FEL: mosquitto kunde inte starta. Kontrollera:"
  echo "   sudo journalctl -u mosquitto -n 30"
  exit 1
fi

echo ""
echo "[3/3] Verifierar att anonymt läge fungerar..."
if mosquitto_pub -h 127.0.0.1 -t fallarm/test -m "anon-ok" 2>/dev/null; then
  echo "      -> anonym publicering lyckades (anonymt läge aktivt)"
else
  echo "VARNING: anonym publicering blockerad - kolla huvudkonfigen för"
  echo "        allow_anonymous=true i /etc/mosquitto/mosquitto.conf"
fi

echo ""
echo "===================================================="
echo "  KLART - MQTT auth avaktiverat"
echo "===================================================="
echo ""
echo "Nästa steg:"
echo "  sudo systemctl restart fallarm-fog.service"
