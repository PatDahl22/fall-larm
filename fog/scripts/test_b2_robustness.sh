#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# test_b2_robustness.sh  —  Fas B-2: signal-failure-test för Fall-Larm
# ─────────────────────────────────────────────────────────────────────────────
#
# Testar att ett fall-larm ALDRIG tappas även om MQTT-brokern är nere
# när fallet inträffar.  Flödet:
#
#   1.  Starta en MQTT-subscriber i bakgrunden (lyssnar på fallarm/events).
#   2.  Stäng ner mosquitto (simulerar nätbortfall / broker-krasch).
#   3.  Vänta 10 s → trigga ett fall på C6 (knapp eller simulatorn).
#   4.  Starta om mosquitto.
#   5.  Vänta 15 s på att C6 ska ansluta och spola NVS-bufferten.
#   6.  Kontrollera att subscribern tog emot minst ett meddelande.
#
# Förutsättningar:
#   - Körs på Raspberry Pi (fog-noden) som root / med sudo-rättigheter.
#   - mosquitto_sub finns installerat (sudo apt install mosquitto-clients).
#   - C6 är flashad med Fas-B2-firmware och ansluten till samma nätverk.
#   - MQTT-credentials exporterade som MQTT_USERNAME / MQTT_PASSWORD
#     (eller inga credentials om anonym åtkomst är aktiverad).
#
# Användning:
#   chmod +x fog/scripts/test_b2_robustness.sh
#   sudo MQTT_USERNAME=edge-device MQTT_PASSWORD=*** ./fog/scripts/test_b2_robustness.sh
#
# Exit-koder:
#   0 = TEST GODKÄNT  (minst ett larm mottaget efter broker-omstart)
#   1 = TEST MISSLYCKADES  (inget larm mottaget inom timeout)
# ─────────────────────────────────────────────────────────────────────────────

set -euo pipefail

# ── Konfiguration ────────────────────────────────────────────────────────────
MQTT_HOST="${MQTT_HOST:-127.0.0.1}"
MQTT_PORT="${MQTT_PORT:-1883}"
MQTT_TOPIC="fallarm/events"
BROKER_DOWN_SECS=10       # Sekunder brokern hålls nere
RECONNECT_WAIT_SECS=20    # Sekunder att vänta på C6-reconnect + flush
SUB_TIMEOUT_SECS=30       # mosquitto_sub lyssnar max denna tid
RECEIVED_FILE="/tmp/fallarm_b2_received_$$"

# ── Hjälpfunktioner ──────────────────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'  # No Color

ts() { date '+%H:%M:%S'; }

log()  { echo -e "$(ts) ${CYAN}[TEST]${NC}  $*"; }
ok()   { echo -e "$(ts) ${GREEN}[OK]${NC}    $*"; }
warn() { echo -e "$(ts) ${YELLOW}[WARN]${NC}  $*"; }
fail() { echo -e "$(ts) ${RED}[FAIL]${NC}  $*" >&2; }

cleanup() {
    kill "${SUB_PID:-}" 2>/dev/null || true
    rm -f "$RECEIVED_FILE"
    # Se till att brokern alltid startas om vid avbrott
    if ! systemctl is-active --quiet mosquitto; then
        warn "mosquitto var fortfarande nere vid cleanup — startar om"
        systemctl start mosquitto
    fi
}
trap cleanup EXIT

require_root() {
    if [[ $EUID -ne 0 ]]; then
        fail "Skriptet kräver root-rättigheter för systemctl. Kör med sudo."
        exit 1
    fi
}

require_cmd() {
    if ! command -v "$1" &>/dev/null; then
        fail "Verktyget '$1' saknas. Installera med: sudo apt install mosquitto-clients"
        exit 1
    fi
}

# ── Bygger mosquitto_sub-argument (med eller utan credentials) ───────────────
build_sub_args() {
    local args=(-h "$MQTT_HOST" -p "$MQTT_PORT" -t "$MQTT_TOPIC" -W "$SUB_TIMEOUT_SECS")
    if [[ -n "${MQTT_USERNAME:-}" ]]; then
        args+=(-u "$MQTT_USERNAME")
    fi
    if [[ -n "${MQTT_PASSWORD:-}" ]]; then
        args+=(-P "$MQTT_PASSWORD")
    fi
    echo "${args[@]}"
}

# ─────────────────────────────────────────────────────────────────────────────
# HUVUD-TEST
# ─────────────────────────────────────────────────────────────────────────────
main() {
    require_root
    require_cmd mosquitto_sub

    echo ""
    echo -e "${CYAN}════════════════════════════════════════════════════${NC}"
    echo -e "${CYAN}   Fall-Larm Fas B-2 — Signal-failure-test          ${NC}"
    echo -e "${CYAN}════════════════════════════════════════════════════${NC}"
    echo ""

    # ── Steg 1: Verifiera att brokern körs ───────────────────────────────────
    log "Kontrollerar att mosquitto körs..."
    if ! systemctl is-active --quiet mosquitto; then
        warn "mosquitto var inte igång — startar det"
        systemctl start mosquitto
        sleep 2
    fi
    ok "mosquitto är aktiv"

    # ── Steg 2: Starta subscriber i bakgrunden ────────────────────────────────
    log "Startar MQTT-subscriber på topic '$MQTT_TOPIC' (timeout ${SUB_TIMEOUT_SECS}s)..."
    # shellcheck disable=SC2046  # word-split är avsiktlig för args-expansion
    mosquitto_sub $(build_sub_args) > "$RECEIVED_FILE" 2>/dev/null &
    SUB_PID=$!
    sleep 1
    if ! kill -0 "$SUB_PID" 2>/dev/null; then
        fail "mosquitto_sub startade inte. Kontrollera credentials och broker-status."
        exit 1
    fi
    ok "Subscriber igång (PID $SUB_PID)"

    # ── Steg 3: Ta ned brokern ─────────────────────────────────────────────────
    echo ""
    log "▶ STEG 3: Stänger ner mosquitto (simulerar nätbortfall)..."
    systemctl stop mosquitto
    ok "mosquitto stoppad"

    # ── Steg 4: Trigga ett fall ────────────────────────────────────────────────
    echo ""
    echo -e "${YELLOW}┌──────────────────────────────────────────────────────┐${NC}"
    echo -e "${YELLOW}│  ÅTGÄRD KRÄVS: Tryck på knappen på ESP32-C6          │${NC}"
    echo -e "${YELLOW}│  (eller simulera ett fall via edge_simulator.py)      │${NC}"
    echo -e "${YELLOW}│                                                        │${NC}"
    echo -e "${YELLOW}│  Du har ${BROKER_DOWN_SECS} sekunder.                              │${NC}"
    echo -e "${YELLOW}└──────────────────────────────────────────────────────┘${NC}"
    echo ""
    log "Väntar ${BROKER_DOWN_SECS}s medan brokern är nere..."
    sleep "$BROKER_DOWN_SECS"

    # ── Steg 5: Starta om brokern ─────────────────────────────────────────────
    echo ""
    log "▶ STEG 5: Startar om mosquitto (simulerar återhämtning)..."
    systemctl start mosquitto
    ok "mosquitto startad — väntar ${RECONNECT_WAIT_SECS}s på C6-reconnect + NVS-flush..."
    sleep "$RECONNECT_WAIT_SECS"

    # ── Steg 6: Kontrollera resultatet ────────────────────────────────────────
    echo ""
    kill "${SUB_PID:-}" 2>/dev/null || true
    wait "$SUB_PID" 2>/dev/null || true

    MSG_COUNT=$(wc -l < "$RECEIVED_FILE" || echo 0)

    echo ""
    echo -e "${CYAN}════════════════════════════════════════════════════${NC}"
    echo -e "${CYAN}   RESULTAT                                          ${NC}"
    echo -e "${CYAN}════════════════════════════════════════════════════${NC}"
    echo ""

    if [[ "$MSG_COUNT" -ge 1 ]]; then
        ok "TEST GODKÄNT — $MSG_COUNT meddelande(n) mottagna efter broker-omstart"
        echo ""
        log "Meddelande(n) (binärt krypterat = förväntat):"
        # Visa byte-count per meddelande snarare än binär blob
        while IFS= read -r line; do
            echo "  → ${#line} bytes mottagna"
        done < "$RECEIVED_FILE"
        echo ""
        ok "NVS-bufferten fungerar korrekt — fallet tappades INTE trots nätbortfall"
        exit 0
    else
        fail "TEST MISSLYCKADES — inga meddelanden mottagna inom timeout"
        echo ""
        echo "  Kontrollera:"
        echo "  1. Att C6 faktiskt trigga ett fall under nedtagningstiden"
        echo "  2. Loggar på C6: pio device monitor | grep -E 'NVS|PUBLISHER'"
        echo "  3. Att credentials i mqtt_config.h matchar mosquitto.conf"
        exit 1
    fi
}

main "$@"
