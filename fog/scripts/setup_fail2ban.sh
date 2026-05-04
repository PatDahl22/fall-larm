#!/usr/bin/env bash
# =============================================================================
# setup_fail2ban.sh — Fas C-2
# Installerar och konfigurerar fail2ban för att skydda Mosquitto mot
# brute-force-attacker på MQTT-auth.
#
# Kör från repo-roten: bash fog/scripts/setup_fail2ban.sh
# =============================================================================
set -euo pipefail

FILTER_SRC="fog/config/fail2ban/mosquitto.filter"
JAIL_SRC="fog/config/fail2ban/fallarm-jail.conf"
FILTER_DST="/etc/fail2ban/filter.d/mosquitto.conf"
JAIL_DST="/etc/fail2ban/jail.d/fallarm-mosquitto.conf"
MOSQ_LOG_DIR="/var/log/mosquitto"
MOSQ_LOG="$MOSQ_LOG_DIR/mosquitto.log"

# ── [1] Installera fail2ban om det saknas ─────────────────────────────────────
if ! command -v fail2ban-client &>/dev/null; then
    echo "=== [1/5] Installerar fail2ban ==="
    sudo apt-get update -qq
    sudo apt-get install -y fail2ban
else
    echo "=== [1/5] fail2ban redan installerat — hoppar över ==="
fi

# ── [2] Se till att Mosquitto skriver till loggfil ────────────────────────────
echo "=== [2/5] Kontrollerar Mosquitto-loggkonfiguration ==="
MOSQ_CONF="/etc/mosquitto/mosquitto.conf"

if [[ -f "$MOSQ_CONF" ]]; then
    # Kontrollera om log_dest file är satt
    if ! grep -q "^log_dest file" "$MOSQ_CONF" 2>/dev/null; then
        echo "  Mosquitto loggar inte till fil — lägger till log_dest i drop-in"
        sudo tee /etc/mosquitto/conf.d/fallarm-logging.conf > /dev/null <<'EOF'
# Fall-Larm — Fas C-2: säkerställ loggning till fil för fail2ban
log_dest file /var/log/mosquitto/mosquitto.log
log_type error
log_type warning
log_type notice
EOF
        sudo mkdir -p "$MOSQ_LOG_DIR"
        sudo touch "$MOSQ_LOG"
        sudo chown mosquitto:mosquitto "$MOSQ_LOG"
        sudo systemctl restart mosquitto
        echo "  Mosquitto omstartad med fil-loggning"
    else
        echo "  Mosquitto loggar redan till fil — OK"
    fi
else
    echo "  VARNING: $MOSQ_CONF saknas — kontrollera Mosquitto-installationen"
fi

# ── [3] Installera filter och jail ────────────────────────────────────────────
echo "=== [3/5] Installerar fail2ban filter och jail ==="
sudo cp "$FILTER_SRC" "$FILTER_DST"
sudo cp "$JAIL_SRC" "$JAIL_DST"
echo "  Filter: $FILTER_DST"
echo "  Jail:   $JAIL_DST"

# ── [4] Starta/ladda om fail2ban ──────────────────────────────────────────────
echo "=== [4/5] Startar om fail2ban ==="
sudo systemctl enable fail2ban
sudo systemctl restart fail2ban
sleep 2

# ── [5] Verifiera att jail är aktiv ───────────────────────────────────────────
echo "=== [5/5] Verifierar att jail 'mosquitto-auth' är aktiv ==="
if sudo fail2ban-client status mosquitto-auth 2>/dev/null | grep -q "Currently banned"; then
    echo ""
    sudo fail2ban-client status mosquitto-auth
    echo ""
    echo "✓ fail2ban jail 'mosquitto-auth' är aktiv"
else
    echo "VARNING: Jail verkar inte aktiv. Kontrollera:"
    echo "  sudo fail2ban-client status"
    echo "  sudo journalctl -u fail2ban -n 30"
fi

echo ""
echo "✓ fail2ban konfigurerat"
echo "  Bannning:     5 misslyckade försök på 120 sek → 10 min blockering"
echo "  Filter:       $FILTER_DST"
echo "  Jail:         $JAIL_DST"
echo "  Mosquitto-log: $MOSQ_LOG"
echo ""
echo "  Testa: bash fog/scripts/test_c2_fail2ban.sh"
echo "  Live-status: sudo fail2ban-client status mosquitto-auth"
echo "  Se bannade IP:er: sudo fail2ban-client get mosquitto-auth banned"
