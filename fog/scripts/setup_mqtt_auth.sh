#!/bin/bash
#
# setup_mqtt_auth.sh - aktiverar MQTT-autentisering på Mosquitto
#
# Vad den gör:
#   1. Skapar en lösenordsfil i /etc/mosquitto/fallarm_passwd med demo-användare
#   2. Installerar fallarm-auth.conf till /etc/mosquitto/conf.d/
#   3. Startar om mosquitto-servicen
#
# Rullas tillbaka med disable_mqtt_auth.sh

set -e

cd "$(dirname "$0")/.."

if [ "$EUID" -ne 0 ]; then
  echo "Detta script kräver sudo. Kör: sudo bash scripts/setup_mqtt_auth.sh"
  exit 1
fi

MOSQ_CONF_DIR="/etc/mosquitto/conf.d"
PASSWD_FILE="/etc/mosquitto/fallarm_passwd"
AUTH_CONF_DEST="${MOSQ_CONF_DIR}/fallarm-auth.conf"
AUTH_CONF_SRC="config/mosquitto/fallarm-auth.conf"

if [ ! -f "$AUTH_CONF_SRC" ]; then
  echo "FEL: hittar inte $AUTH_CONF_SRC (kör från fog-mappen)"
  exit 1
fi

echo "===================================================="
echo "  Aktiverar MQTT-autentisering"
echo "===================================================="

echo ""
echo "[1/4] Skapar lösenordsfil i $PASSWD_FILE..."
rm -f "$PASSWD_FILE"
touch "$PASSWD_FILE"
chmod 600 "$PASSWD_FILE"
chown mosquitto:mosquitto "$PASSWD_FILE" 2>/dev/null || true

mosquitto_passwd -b "$PASSWD_FILE" fog-hub pi-fallarm-2026
mosquitto_passwd -b "$PASSWD_FILE" edge-device sensor-fallarm-2026
echo "      -> fog-hub och edge-device inlagda"

echo ""
echo "[2/4] Installerar $AUTH_CONF_DEST..."
cp "$AUTH_CONF_SRC" "$AUTH_CONF_DEST"
chmod 644 "$AUTH_CONF_DEST"

echo ""
echo "[3/4] Startar om mosquitto-service..."
systemctl restart mosquitto
sleep 1

if ! systemctl is-active --quiet mosquitto; then
  echo ""
  echo "FEL: mosquitto kunde inte starta. Rullar tillbaka..."
  rm -f "$AUTH_CONF_DEST"
  systemctl restart mosquitto
  echo "Kontrollera: sudo journalctl -u mosquitto -n 30"
  exit 1
fi

echo ""
echo "[4/4] Verifierar att auth fungerar..."
# Försök publicera utan credentials - ska misslyckas
if timeout 3 mosquitto_pub -h 127.0.0.1 -t fallarm/test -m "no-auth-test" 2>/dev/null; then
  echo "VARNING: anonym publicering lyckades (auth ej aktiv?)"
else
  echo "      -> anonym publicering blockerad (bra!)"
fi

# Publicera med credentials - ska lyckas
if mosquitto_pub -h 127.0.0.1 -u fog-hub -P pi-fallarm-2026 \
    -t fallarm/test -m "auth-test" 2>/dev/null; then
  echo "      -> autentiserad publicering lyckades (bra!)"
else
  echo "VARNING: autentiserad publicering misslyckades - kolla config"
fi

echo ""
echo "===================================================="
echo "  KLART - MQTT auth aktiverad"
echo "===================================================="
echo ""
echo "Användare:"
echo "  fog-hub        pi-fallarm-2026     (subscriber)"
echo "  edge-device    sensor-fallarm-2026  (publisher)"
echo ""
echo "Nästa steg:"
echo "  sudo systemctl restart fallarm-fog.service"
echo ""
echo "Rollback vid behov:"
echo "  sudo bash scripts/disable_mqtt_auth.sh"
