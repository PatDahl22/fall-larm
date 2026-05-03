#!/usr/bin/env bash
# =============================================================================
# gen_certs.sh — Fas C-1
# Genererar en intern CA + Mosquitto-servercertifikat för TLS på port 8883.
#
# Skapar katalogen fog/config/certs/ med:
#   ca.key         — CA:ns privata nyckel (HEMLIG, gitignored)
#   ca.crt         — CA:ns certifikat (delas med fog + edge)
#   server.key     — Mosquitto-serverns privata nyckel (HEMLIG, gitignored)
#   server.csr     — Signeringsbegäran (temporär)
#   server.crt     — Mosquitto-serverns certifikat, signerat av CA
#
# För mTLS (Fas C-3) används gen_device_cert.sh för per-enhet-certifikat.
#
# Användning:
#   cd IoT-Fall_Larm-main
#   bash fog/scripts/gen_certs.sh
#
# Krav: openssl installerat (finns normalt på Raspberry Pi OS).
# =============================================================================
set -euo pipefail

CERTS_DIR="fog/config/certs"
CA_SUBJECT="/C=SE/ST=Stockholm/O=FallLarm/CN=FallLarm-CA"
SERVER_SUBJECT="/C=SE/ST=Stockholm/O=FallLarm/CN=fallarm-broker"
DAYS_CA=3650     # CA giltig 10 år
DAYS_CERT=825    # Server-cert giltig ~2,25 år (Apples max för TLS)

# Broker-IP och hostname som edge-enheten kommer ansluta mot.
# Uppdatera BROKER_IP till Raspberry Pi:ns LAN-IP.
BROKER_IP="${FALLARM_BROKER_IP:-192.168.0.67}"
BROKER_HOSTNAME="${FALLARM_BROKER_HOSTNAME:-fallarm-broker}"

mkdir -p "$CERTS_DIR"

echo "=== [1/4] Genererar CA-nyckel och CA-certifikat ==="
openssl genrsa -out "$CERTS_DIR/ca.key" 4096

openssl req -x509 -new -nodes \
    -key "$CERTS_DIR/ca.key" \
    -sha256 \
    -days "$DAYS_CA" \
    -subj "$CA_SUBJECT" \
    -out "$CERTS_DIR/ca.crt"

echo "=== [2/4] Genererar server-nyckel ==="
openssl genrsa -out "$CERTS_DIR/server.key" 2048

echo "=== [3/4] Skapar server-CSR ==="
openssl req -new -key "$CERTS_DIR/server.key" \
    -subj "$SERVER_SUBJECT" \
    -out "$CERTS_DIR/server.csr"

echo "=== [4/4] Signerar server-certifikat med CA ==="
# SAN (Subject Alternative Name) krävs av moderna TLS-stackar.
# Inkluderar IP-adress och hostname så att ESP-IDF:s mbedTLS
# kan verifiera certifikatet mot broker-URI:n.
openssl x509 -req \
    -in "$CERTS_DIR/server.csr" \
    -CA "$CERTS_DIR/ca.crt" \
    -CAkey "$CERTS_DIR/ca.key" \
    -CAcreateserial \
    -out "$CERTS_DIR/server.crt" \
    -days "$DAYS_CERT" \
    -sha256 \
    -extfile <(printf "subjectAltName=IP:%s,DNS:%s,DNS:localhost" \
                "$BROKER_IP" "$BROKER_HOSTNAME")

# Städa CSR-filen — den behövs inte längre
rm -f "$CERTS_DIR/server.csr"

echo ""
echo "✓ Certifikat genererade i $CERTS_DIR/"
echo "  ca.key      — CA-nyckel (HEMLIG, läggs till .gitignore)"
echo "  ca.crt      — CA-certifikat (kopieras till edge som inbäddad C-array)"
echo "  server.key  — Broker-nyckel (HEMLIG)"
echo "  server.crt  — Broker-certifikat"
echo ""
echo "Nästa steg:"
echo "  1. Kopiera ca.crt till edge/src/ (används av gen_ca_cert_array.py)"
echo "  2. Kör fog/scripts/setup_tls.sh för att konfigurera Mosquitto"
echo "  3. Kör fog/scripts/gen_device_cert.sh <device_id> för mTLS (Fas C-3)"
