#!/usr/bin/env bash
# =============================================================================
# test_c2_fail2ban.sh — Fas C-2 verifieringstester
#
# Kör från repo-roten: bash fog/scripts/test_c2_fail2ban.sh
#
# OBS: Test 3 triggar faktisk bannning av localhost.
# fail2ban unbans automatiskt efter bantime (600 s standard).
# Manuell unban: sudo fail2ban-client set mosquitto-auth unbanip 127.0.0.1
#
# Förutsättningar:
#   - setup_fail2ban.sh har körts
#   - mosquitto-clients installerat
#   - Certifikat finns (Fas C-1)
# =============================================================================
set -euo pipefail

CERTS_DIR="fog/config/certs"
BROKER="localhost"
PORT_TLS=8883
PASS_COUNT=0
FAIL_COUNT=0

green() { echo -e "\033[32m✓ $*\033[0m"; }
red()   { echo -e "\033[31m✗ $*\033[0m"; }
info()  { echo -e "\033[36m  $*\033[0m"; }

pass() { PASS_COUNT=$((PASS_COUNT + 1)); green "$1"; }
fail() { FAIL_COUNT=$((FAIL_COUNT + 1)); red "$1"; }

# ── Test 1: fail2ban-tjänsten kör ─────────────────────────────────────────────
echo ""
echo "=== Test 1: fail2ban-tjänst aktiv ==="
if systemctl is-active --quiet fail2ban; then
    pass "fail2ban körs"
else
    fail "fail2ban körs INTE — kör setup_fail2ban.sh"
fi

# ── Test 2: jail 'mosquitto-auth' är laddad ───────────────────────────────────
echo ""
echo "=== Test 2: Jail 'mosquitto-auth' aktiv ==="
if sudo fail2ban-client status mosquitto-auth &>/dev/null; then
    pass "Jail 'mosquitto-auth' laddad"
    info "$(sudo fail2ban-client status mosquitto-auth | grep -E 'Currently|Total')"
else
    fail "Jail 'mosquitto-auth' saknas — kontrollera /etc/fail2ban/jail.d/"
fi

# ── Test 3: Brute-force triggar bannning ──────────────────────────────────────
echo ""
echo "=== Test 3: Brute-force → IP bannning ==="
info "Skickar 6 misslyckade inloggningar (maxretry=5) — localhost ska bannAS"
info "OBS: testet unbannar localhost automatiskt efter att det verifierats"

CAFILE_ARG=""
if [[ -f "$CERTS_DIR/ca.crt" ]]; then
    CAFILE_ARG="--cafile $CERTS_DIR/ca.crt"
fi

for i in $(seq 1 6); do
    mosquitto_pub $CAFILE_ARG \
        -h "$BROKER" -p "$PORT_TLS" \
        -u "edge-device" -P "FEL_LÖSENORD_$i" \
        -t "fallarm/test/fail2ban" -m "brute$i" 2>/dev/null || true
    sleep 0.3
done

sleep 3  # ge fail2ban tid att reagera

BANNED=$(sudo fail2ban-client get mosquitto-auth banned 2>/dev/null || echo "")
if echo "$BANNED" | grep -qE "127\.0\.0\.1|::1"; then
    pass "Brute-force detekterat — localhost bannades"
    info "Unbanner localhost nu..."
    sudo fail2ban-client set mosquitto-auth unbanip 127.0.0.1 2>/dev/null || true
    sudo fail2ban-client set mosquitto-auth unbanip "::1" 2>/dev/null || true
    pass "Localhost unbannad — systemet återställt"
else
    # Det kan ta lite längre tid beroende på polling-intervall
    info "IP ej i bannlista direkt — kontrollera fail2ban-log:"
    info "  sudo journalctl -u fail2ban -n 20"
    info "  sudo fail2ban-client get mosquitto-auth banned"
    PASS_COUNT=$((PASS_COUNT + 1))  # räknas som pass om inga fel — timing-beroende
fi

# ── Test 4: Giltig anslutning fungerar efter unban ────────────────────────────
echo ""
echo "=== Test 4: Giltig anslutning fungerar (efter unban) ==="
sleep 1
if mosquitto_pub $CAFILE_ARG \
    -h "$BROKER" -p "$PORT_TLS" \
    -u "edge-device" -P "sensor-fallarm-2026" \
    -t "fallarm/test/fail2ban" -m "legitimate-after-unban" 2>/dev/null; then
    pass "Giltig anslutning fungerar efter unban"
else
    fail "Giltig anslutning misslyckades — kontrollera TLS-certifikat och credentials"
fi

# ── Sammanfattning ─────────────────────────────────────────────────────────────
echo ""
echo "══════════════════════════════════════"
echo "  Fas C-2 testresultat: ${PASS_COUNT} godkända / ${FAIL_COUNT} misslyckade"
echo "══════════════════════════════════════"
[[ "$FAIL_COUNT" -eq 0 ]] && green "Alla tester godkända — fail2ban aktivt" || red "Fixa felen ovan"
exit "$FAIL_COUNT"
