#!/usr/bin/env bash
# =============================================================================
# gen_device_cert.sh — Fas C-3
# Genererar ett per-enhet-certifikat signerat av projektets interna CA.
#
# Varje fysisk ESP32-C6 (och fog-hubben) får ett unikt certifikat som
# identifierar enheten mot Mosquitto-brokern via mTLS.
# Om en enhet komprometteras revokeras bara dess certifikat — övriga
# enheter påverkas inte (till skillnad från delade lösenord).
#
# Användning:
#   # Skapa certifikat för en ESP32-C6
#   bash fog/scripts/gen_device_cert.sh esp32-c6-01
#
#   # Skapa certifikat för fog-hubben
#   bash fog/scripts/gen_device_cert.sh fog-hub
#
#   # Skapa med specifik IP i SAN (om enheten har fast IP)
#   DEVICE_IP=192.168.0.50 bash fog/scripts/gen_device_cert.sh esp32-c6-01
#
# Krav: gen_certs.sh har körts (CA-nyckel och CA-certifikat finns)
# Output: fog/config/certs/devices/<device_id>/{client.crt,client.key}
# =============================================================================
set -euo pipefail

DEVICE_ID="${1:-}"
if [[ -z "$DEVICE_ID" ]]; then
    echo "Användning: $0 <device_id>" >&2
    echo "Exempel:    $0 esp32-c6-01" >&2
    exit 1
fi

CERTS_DIR="fog/config/certs"
DEVICE_DIR="$CERTS_DIR/devices/$DEVICE_ID"
CA_KEY="$CERTS_DIR/ca.key"
CA_CRT="$CERTS_DIR/ca.crt"
DAYS_CERT=825
DEVICE_IP="${DEVICE_IP:-}"

# Kontrollera att CA finns
for f in "$CA_KEY" "$CA_CRT"; do
    if [[ ! -f "$f" ]]; then
        echo "FEL: $f saknas. Kör gen_certs.sh först." >&2
        exit 1
    fi
done

mkdir -p "$DEVICE_DIR"

echo "=== [1/3] Genererar nyckel för $DEVICE_ID ==="
openssl genrsa -out "$DEVICE_DIR/client.key" 2048

echo "=== [2/3] Skapar CSR ==="
openssl req -new \
    -key "$DEVICE_DIR/client.key" \
    -subj "/C=SE/ST=Stockholm/O=FallLarm/CN=$DEVICE_ID" \
    -out "$DEVICE_DIR/client.csr"

echo "=== [3/3] Signerar med CA ==="
# SAN inkluderar device_id som DNS-namn (och ev. IP om satt)
SAN_VALUE="DNS:$DEVICE_ID"
if [[ -n "$DEVICE_IP" ]]; then
    SAN_VALUE="$SAN_VALUE,IP:$DEVICE_IP"
fi

openssl x509 -req \
    -in "$DEVICE_DIR/client.csr" \
    -CA "$CA_CRT" \
    -CAkey "$CA_KEY" \
    -CAcreateserial \
    -out "$DEVICE_DIR/client.crt" \
    -days "$DAYS_CERT" \
    -sha256 \
    -extfile <(printf "subjectAltName=%s\nextendedKeyUsage=clientAuth" "$SAN_VALUE")

# Städa CSR
rm -f "$DEVICE_DIR/client.csr"

echo ""
echo "✓ Klientcertifikat genererat i $DEVICE_DIR/"
echo "  client.key  — HEMLIG privat nyckel"
echo "  client.crt  — Certifikat, signerat av FallLarm-CA (CN=$DEVICE_ID)"
echo ""
echo "För ESP32-C6 ($DEVICE_ID):"
echo "  cp $DEVICE_DIR/client.crt edge/src/client.crt"
echo "  cp $DEVICE_DIR/client.key edge/src/client.key"
echo "  Avkommentera EMBED_FILES och mTLS-koden i edge/src/CMakeLists.txt och mqtt.c"
echo ""
echo "För fog-hubbens MQTT-klient:"
echo "  Sätt i config/.env:"
echo "    MQTT_TLS_CERTFILE=$DEVICE_DIR/client.crt"
echo "    MQTT_TLS_KEYFILE=$DEVICE_DIR/client.key"
