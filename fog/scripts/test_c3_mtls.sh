#!/usr/bin/env bash
# =============================================================================
# test_c3_mtls.sh — Fas C-3 verifieringstester
#
# Kör från repo-roten: bash fog/scripts/test_c3_mtls.sh
#
# Förutsättningar:
#   - setup_mtls.sh har körts
#   - gen_device_cert.sh har körts för fog-hub och esp32-c6-01
#   - mosquitto-clients installerat
# =============================================================================
set -euo pipefail

CERTS_DIR="fog/config/certs"
BROKER="localhost"
PORT_TLS=8883
TOPIC="fallarm/test/mtls"
PASS_COUNT=0
FAIL_COUNT=0

green() { echo -e "\033[32m✓ $*\033[0m"; }
red()   { echo -e "\033[31m✗ $*\033[0m"; }
info()  { echo -e "\033[36m  $*\033[0m"; }

pass() { PASS_COUNT=$((PASS_COUNT + 1)); green "$1"; }
fail() { FAIL_COUNT=$((FAIL_COUNT + 1)); red "$1"; }

# Kontrollera att certifikat finns
for device in "fog-hub" "esp32-c6-01"; do
    if [[ ! -d "$CERTS_DIR/devices/$device" ]]; then
        echo "VARNING: $CERTS_DIR/devices/$device saknas."
        echo "  Kör: bash fog/scripts/gen_device_cert.sh $device"
    fi
done

# ── Test 1: mTLS-handshake lyckas med giltigt klientcertifikat ────────────────
echo ""
echo "=== Test 1: mTLS-handshake med giltigt klientcertifikat (fog-hub) ==="

FOG_CERT="$CERTS_DIR/devices/fog-hub/client.crt"
FOG_KEY="$CERTS_DIR/devices/fog-hub/client.key"

if [[ -f "$FOG_CERT" && -f "$FOG_KEY" ]]; then
    if openssl s_client \
            -connect "${BROKER}:${PORT_TLS}" \
            -CAfile "$CERTS_DIR/ca.crt" \
            -cert "$FOG_CERT" \
            -key "$FOG_KEY" \
            -verify_return_error \
            </dev/null 2>&1 | grep -q "Verify return code: 0 (ok)"; then
        pass "mTLS-handshake lyckad med fog-hub-certifikat"
    else
        fail "mTLS-handshake misslyckades för fog-hub"
    fi
else
    info "fog-hub-certifikat saknas — hoppar Test 1"
    info "Kör: bash fog/scripts/gen_device_cert.sh fog-hub"
fi

# ── Test 2: Anslutning utan klientcertifikat avvisas ─────────────────────────
echo ""
echo "=== Test 2: Anslutning utan klientcertifikat avvisas ==="
info "Förväntat: brokern stänger anslutningen (require_certificate true)"

RESULT=$(openssl s_client \
    -connect "${BROKER}:${PORT_TLS}" \
    -CAfile "$CERTS_DIR/ca.crt" \
    </dev/null 2>&1 || true)

if echo "$RESULT" | grep -qiE "alert|handshake failure|certificate required|no peer certificate|tlsv1 alert"; then
    pass "Anslutning utan klientcertifikat avvisad korrekt"
else
    # Mosquitto kan välja att inte stänga TLS-handshaken men avvisa på MQTT-nivå
    info "TLS-laget stängde inte — verifierar på MQTT-nivå"
    if ! mosquitto_pub \
            --cafile "$CERTS_DIR/ca.crt" \
            -h "$BROKER" -p "$PORT_TLS" \
            -t "$TOPIC" -m "no-cert-test" 2>/dev/null; then
        pass "Anslutning utan klientcertifikat avvisad på MQTT-nivå"
    else
        fail "Anslutning utan klientcertifikat accepterades — kontrollera require_certificate"
    fi
fi

# ── Test 3: Publish/subscribe med per-enhet-certifikat ────────────────────────
echo ""
echo "=== Test 3: mTLS publish/subscribe med per-enhet-certifikat ==="

SIM_CERT="$CERTS_DIR/devices/esp32-c6-01/client.crt"
SIM_KEY="$CERTS_DIR/devices/esp32-c6-01/client.key"

if [[ -f "$FOG_CERT" && -f "$FOG_KEY" && -f "$SIM_CERT" && -f "$SIM_KEY" ]]; then
    RECV_FILE=$(mktemp)

    # Subscriber med fog-hub-certifikat
    timeout 6 mosquitto_sub \
        --cafile "$CERTS_DIR/ca.crt" \
        --cert "$FOG_CERT" --key "$FOG_KEY" \
        -h "$BROKER" -p "$PORT_TLS" \
        -t "$TOPIC" -C 1 \
        > "$RECV_FILE" 2>/dev/null &
    SUB_PID=$!
    sleep 1

    # Publisher med esp32-c6-01-certifikat
    mosquitto_pub \
        --cafile "$CERTS_DIR/ca.crt" \
        --cert "$SIM_CERT" --key "$SIM_KEY" \
        -h "$BROKER" -p "$PORT_TLS" \
        -t "$TOPIC" -m "mtls-test-payload" 2>/dev/null

    wait $SUB_PID 2>/dev/null || true

    if grep -q "mtls-test-payload" "$RECV_FILE" 2>/dev/null; then
        pass "mTLS pub/sub med per-enhet-certifikat fungerar"
    else
        fail "mTLS pub/sub misslyckades — kontrollera mosquitto-log"
    fi
    rm -f "$RECV_FILE"
else
    info "Saknar certifikat för esp32-c6-01 — hoppar Test 3"
    info "Kör: bash fog/scripts/gen_device_cert.sh esp32-c6-01"
fi

# ── Test 4: Certifikat från annan CA avvisas ──────────────────────────────────
echo ""
echo "=== Test 4: Certifikat signerat av annan CA avvisas ==="
info "Förväntat: broker avvisar certifikat som inte signerats av FallLarm-CA"

# Skapa ett självsignerat certifikat (inte från vår CA)
TMP_DIR=$(mktemp -d)
openssl req -x509 -newkey rsa:2048 -nodes \
    -keyout "$TMP_DIR/fake.key" \
    -out "$TMP_DIR/fake.crt" \
    -days 1 \
    -subj "/CN=attacker" 2>/dev/null

if ! mosquitto_pub \
        --cafile "$CERTS_DIR/ca.crt" \
        --cert "$TMP_DIR/fake.crt" \
        --key "$TMP_DIR/fake.key" \
        -h "$BROKER" -p "$PORT_TLS" \
        -t "$TOPIC" -m "fake-cert" 2>/dev/null; then
    pass "Certifikat från okänd CA avvisas korrekt"
else
    fail "Certifikat från okänd CA accepterades — allvarligt fel"
fi
rm -rf "$TMP_DIR"

# ── Sammanfattning ─────────────────────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════"
echo "  Fas C-3 testresultat: ${PASS_COUNT} godkända / ${FAIL_COUNT} misslyckade"
echo "══════════════════════════════════════"
[[ "$FAIL_COUNT" -eq 0 ]] && green "Alla tester godkända — mTLS aktivt" || red "Fixa felen ovan"
exit "$FAIL_COUNT"
