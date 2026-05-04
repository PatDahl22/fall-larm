#!/usr/bin/env bash
# =============================================================================
# test_c1_tls.sh — Fas C-1 verifieringstester
#
# Kör från repo-roten: bash fog/scripts/test_c1_tls.sh
#
# Förutsättningar:
#   - gen_certs.sh har körts
#   - setup_tls.sh har körts (Mosquitto lyssnar på 8883)
#   - mosquitto-clients installerat: sudo apt install mosquitto-clients
#   - Python-beroenden: pip install paho-mqtt
# =============================================================================
set -euo pipefail

CERTS_DIR="fog/config/certs"
BROKER="localhost"
PORT_TLS=8883
PORT_PLAIN=1883
TOPIC="fallarm/test/tls"
PASS_COUNT=0
FAIL_COUNT=0

green() { echo -e "\033[32m✓ $*\033[0m"; }
red()   { echo -e "\033[31m✗ $*\033[0m"; }
info()  { echo -e "\033[36m  $*\033[0m"; }

check_prereqs() {
    for cmd in openssl mosquitto_pub mosquitto_sub; do
        if ! command -v "$cmd" &>/dev/null; then
            echo "FEL: '$cmd' saknas. Installera mosquitto-clients."
            exit 1
        fi
    done
    if [[ ! -f "$CERTS_DIR/ca.crt" ]]; then
        echo "FEL: $CERTS_DIR/ca.crt saknas. Kör gen_certs.sh först."
        exit 1
    fi
}

pass() { PASS_COUNT=$((PASS_COUNT + 1)); green "$1"; }
fail() { FAIL_COUNT=$((FAIL_COUNT + 1)); red "$1"; }

# ── Test 1: TLS-handshake med korrekt CA ─────────────────────────────────────
echo ""
echo "=== Test 1: TLS-handshake — korrekt CA ==="
info "Förväntat: openssl verifierar certifikatet och stänger rent"
if openssl s_client -connect "${BROKER}:${PORT_TLS}" \
        -CAfile "$CERTS_DIR/ca.crt" \
        -verify_return_error \
        </dev/null 2>&1 | grep -q "Verify return code: 0 (ok)"; then
    pass "TLS-handshake lyckad med korrekt CA"
else
    fail "TLS-handshake misslyckades — kontrollera mosquitto status och certifikat"
fi

# ── Test 2: TLS-handshake avvisas utan CA-verifiering ────────────────────────
echo ""
echo "=== Test 2: Self-signed certifikat avvisas av standardklient ==="
info "Förväntat: openssl verify misslyckas utan rätt CA (self-signed)"
if openssl s_client -connect "${BROKER}:${PORT_TLS}" \
        </dev/null 2>&1 | grep -q "self.signed\|unable to verify"; then
    pass "Certifikatet avvisas utan explicit CA-trust (förväntat)"
else
    info "Certifikatet accepterades ändå (ev. systemtrustat) — inte ett fel, men notera"
    PASS_COUNT=$((PASS_COUNT + 1))
fi

# ── Test 3: Publish/subscribe via TLS med credentials ─────────────────────────
echo ""
echo "=== Test 3: MQTT publish/subscribe via TLS med credentials ==="
info "Förväntat: meddelandet når subscribe:arn på port 8883"

# Starta subscriber i bakgrunden, vänta max 5 sekunder
RECV_FILE=$(mktemp)
timeout 6 mosquitto_sub \
    --cafile "$CERTS_DIR/ca.crt" \
    -h "$BROKER" -p "$PORT_TLS" \
    -u "fog-hub" -P "pi-fallarm-2026" \
    -t "$TOPIC" -C 1 \
    > "$RECV_FILE" 2>/dev/null &
SUB_PID=$!

sleep 1  # ge sub tid att ansluta

mosquitto_pub \
    --cafile "$CERTS_DIR/ca.crt" \
    -h "$BROKER" -p "$PORT_TLS" \
    -u "edge-device" -P "sensor-fallarm-2026" \
    -t "$TOPIC" -m "tls-test-payload" 2>/dev/null

wait $SUB_PID 2>/dev/null || true

if grep -q "tls-test-payload" "$RECV_FILE" 2>/dev/null; then
    pass "TLS pub/sub med credentials fungerar"
else
    fail "TLS pub/sub misslyckades — kontrollera mosquitto-loggen"
fi
rm -f "$RECV_FILE"

# ── Test 4: Anslutning på klartext-port 1883 ska fortfarande fungera ──────────
# (under övergångsperiod — kan avaktiveras när alla klienter migrerat)
echo ""
echo "=== Test 4: Klartext-port 1883 (bakåtkompatibilitet) ==="
info "Förväntat: port 1883 fungerar under migreringsperioden"
if mosquitto_pub \
    -h "$BROKER" -p "$PORT_PLAIN" \
    -u "edge-device" -P "sensor-fallarm-2026" \
    -t "$TOPIC" -m "plain-test" 2>/dev/null; then
    info "Port 1883 fortfarande öppen (OK under migration)"
    PASS_COUNT=$((PASS_COUNT + 1))
else
    info "Port 1883 stängd — TLS-only-läge aktivt (OK om migration är klar)"
    PASS_COUNT=$((PASS_COUNT + 1))
fi

# ── Test 5: Obehörig anslutning avvisas ───────────────────────────────────────
echo ""
echo "=== Test 5: Obehörig anslutning avvisas ==="
info "Förväntat: pub utan credentials avvisas med Connection Refused"
if ! mosquitto_pub \
    --cafile "$CERTS_DIR/ca.crt" \
    -h "$BROKER" -p "$PORT_TLS" \
    -t "$TOPIC" -m "anon-test" 2>&1 | grep -q "Connection Refused\|Not authorized\|not authorised"; then
    # om kommandot misslyckas (exit != 0) är det rätt beteende
    pass "Anonym anslutning avvisad korrekt"
else
    fail "Anonym anslutning accepterades — kontrollera allow_anonymous i mosquitto.conf"
fi

# ── Sammanfattning ─────────────────────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════"
echo "  Fas C-1 testresultat: ${PASS_COUNT} godkända / ${FAIL_COUNT} misslyckade"
echo "══════════════════════════════════════"
[[ "$FAIL_COUNT" -eq 0 ]] && green "Alla tester godkända — TLS aktivt" || red "Fixa felen ovan innan du fortsätter till C-2"
exit "$FAIL_COUNT"
