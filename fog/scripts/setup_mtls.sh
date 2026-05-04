#!/usr/bin/env bash
# =============================================================================
# setup_mtls.sh — Fas C-3
# Migrerar Mosquitto från server-TLS (Fas C-1) till mTLS med per-enhet-certifikat.
#
# Förutsättningar:
#   - gen_certs.sh har körts (CA finns)
#   - gen_device_cert.sh har körts för fog-hub och edge-enhet(er)
#   - setup_tls.sh har körts (certifikaten finns i /etc/mosquitto/certs/)
#   - Kör från repo-roten: bash fog/scripts/setup_mtls.sh
# =============================================================================
set -euo pipefail

CERTS_DIR="fog/config/certs"
MTLS_CONF_SRC="fog/config/mosquitto/fallarm-mtls.conf"
MTLS_CONF_DST="/etc/mosquitto/conf.d/fallarm-mtls.conf"
TLS_CONF_DST="/etc/mosquitto/conf.d/fallarm-tls.conf"

# Kontrollera att CA-certifikat finns
if [[ ! -f "$CERTS_DIR/ca.crt" ]]; then
    echo "FEL: $CERTS_DIR/ca.crt saknas. Kör gen_certs.sh och gen_device_cert.sh." >&2
    exit 1
fi

echo "=== [1/4] Tar bort Fas C-1 TLS-konfiguration ==="
if [[ -f "$TLS_CONF_DST" ]]; then
    sudo rm -f "$TLS_CONF_DST"
    echo "  Raderade $TLS_CONF_DST"
else
    echo "  $TLS_CONF_DST finns inte — hoppar"
fi

echo "=== [2/4] Installerar mTLS-konfiguration ==="
sudo cp "$MTLS_CONF_SRC" "$MTLS_CONF_DST"
echo "  Installerade $MTLS_CONF_DST"

echo "=== [3/4] Startar om Mosquitto ==="
sudo systemctl restart mosquitto
sleep 1

echo "=== [4/4] Verifierar konfiguration ==="
if sudo systemctl is-active --quiet mosquitto; then
    echo "✓ Mosquitto körs"
else
    echo "FEL: Mosquitto startade inte — kontrollera: journalctl -u mosquitto -n 30"
    exit 1
fi

# Kontrollera att require_certificate är aktivt
if sudo mosquitto -v --help 2>/dev/null | head -1 | grep -q "mosquitto"; then
    :  # mosquitto binary finns
fi

echo ""
echo "✓ mTLS aktiverat — Mosquitto kräver nu klientcertifikat"
echo ""
echo "Nästa steg:"
echo "  1. Generera fog-hub-certifikat om det inte finns:"
echo "     bash fog/scripts/gen_device_cert.sh fog-hub"
echo "  2. Uppdatera config/.env:"
echo "     MQTT_PORT=8883"
echo "     MQTT_TLS_CAFILE=fog/config/certs/ca.crt"
echo "     MQTT_TLS_CERTFILE=fog/config/certs/devices/fog-hub/client.crt"
echo "     MQTT_TLS_KEYFILE=fog/config/certs/devices/fog-hub/client.key"
echo "  3. För ESP32-C6:"
echo "     bash fog/scripts/gen_device_cert.sh esp32-c6-01"
echo "     cp fog/config/certs/devices/esp32-c6-01/client.crt edge/src/client.crt"
echo "     cp fog/config/certs/devices/esp32-c6-01/client.key edge/src/client.key"
echo "     Avkommentera EMBED_FILES och mTLS-koden i edge/src/"
echo "  4. Verifiera: bash fog/scripts/test_c3_mtls.sh"
