#!/bin/bash
set -e

cd "$(dirname "$0")/.."

# Ladda .env om den finns (sätter TLS, auth, crypto m.m.)
ENV_FILE="config/.env"
if [ -f "$ENV_FILE" ]; then
    echo "Laddar inställningar från $ENV_FILE"
    set -a
    source "$ENV_FILE"
    set +a
else
    echo "Ingen $ENV_FILE hittad — kör med demo-defaults (port 1883, ingen TLS/crypto)"
    export MQTT_HOST=127.0.0.1
    export MQTT_PORT=1883
    export MQTT_TOPIC=fallarm/events
    export MQTT_USERNAME=fog-hub
    export MQTT_PASSWORD=pi-fallarm-2026
    export DB_PATH=database/fall_larm_demo.db
    export APP_NAME=fallarm-fog-hub
fi

echo "---"
echo "MQTT   : $MQTT_HOST:$MQTT_PORT  topic=$MQTT_TOPIC"
echo "AUTH   : ${MQTT_USERNAME:-(ingen)}"
echo "DB     : $DB_PATH"
echo "CRYPTO : $([ -n "${FALLARM_CRYPTO_KEY}" ] && echo true || echo false)"
echo "---"

source .venv/bin/activate
python3 -m src.main
