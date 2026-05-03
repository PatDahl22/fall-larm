#!/usr/bin/env bash
# =============================================================================
# setup_tls.sh — Fas C-1
# Konfigurerar Mosquitto för TLS på port 8883.
#
# Förutsättningar:
#   - gen_certs.sh har körts (fog/config/certs/ innehåller ca.crt, server.*)
#   - Mosquitto är installerat (sudo apt install mosquitto)
#   - Skriptet körs från repo-roten: bash fog/scripts/setup_tls.sh
#
# Vad skriptet gör:
#   1. Kopierar certifikat till /etc/mosquitto/certs/
#   2. Installerar TLS-konfigfilen som drop-in i /etc/mosquitto/conf.d/
#   3. Startar om Mosquitto
#   4. Verifierar att port 8883 lyssnar
# =============================================================================
set -euo pipefail

CERTS_DIR="fog/config/certs"
CONF_SRC="fog/config/mosquitto/fallarm-tls.conf"
MQTT_CERTS_DST="/etc/mosquitto/certs"
MQTT_CONF_DST="/etc/mosquitto/conf.d/fallarm-tls.conf"

# Kontrollera att certifikaten finns
for f in ca.crt server.crt server.key; do
    if [[ ! -f "$CERTS_DIR/$f" ]]; then
        echo "FEL: $CERTS_DIR/$f saknas. Kör gen_certs.sh först." >&2
        exit 1
    fi
done

echo "=== [1/4] Kopierar certifikat till $MQTT_CERTS_DST/ ==="
sudo mkdir -p "$MQTT_CERTS_DST"
sudo cp "$CERTS_DIR/ca.crt"     "$MQTT_CERTS_DST/fallarm-ca.crt"
sudo cp "$CERTS_DIR/server.crt" "$MQTT_CERTS_DST/fallarm-server.crt"
sudo cp "$CERTS_DIR/server.key" "$MQTT_CERTS_DST/fallarm-server.key"

# Mosquitto-processen körs som användaren mosquitto — den måste kunna läsa nyckeln
sudo chown mosquitto:mosquitto "$MQTT_CERTS_DST/fallarm-server.key"
sudo chmod 640 "$MQTT_CERTS_DST/fallarm-server.key"

echo "=== [2/4] Installerar TLS-konfiguration ==="
sudo cp "$CONF_SRC" "$MQTT_CONF_DST"

echo "=== [3/4] Startar om Mosquitto ==="
sudo systemctl restart mosquitto

echo "=== [4/4] Verifierar att port 8883 lyssnar ==="
sleep 1
if ss -tlnp 2>/dev/null | grep -q ":8883 "; then
    echo "✓ Port 8883 (MQTTS) lyssnar"
else
    echo "VARNING: Port 8883 verkar inte lyssna. Kontrollera: journalctl -u mosquitto -n 30"
fi

echo ""
echo "✓ TLS-konfiguration installerad"
echo "  Testa med: openssl s_client -connect localhost:8883 -CAfile $CERTS_DIR/ca.crt"
echo "  Kör sedan: bash fog/scripts/test_c1_tls.sh"
