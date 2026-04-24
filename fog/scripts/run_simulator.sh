#!/bin/bash
set -e

cd "$(dirname "$0")/.."

MODE="${1:-both}"

export MQTT_HOST=127.0.0.1
export MQTT_PORT=1883
export MQTT_TOPIC=fallarm/events

# Ladda simulator-credentials om sådana finns (från config/.env.sim om den existerar)
SIM_ENV="config/.env.sim"
if [ -f "$SIM_ENV" ]; then
  echo "Laddar simulator-credentials från $SIM_ENV"
  set -a
  # shellcheck disable=SC1090
  source "$SIM_ENV"
  set +a
fi

echo "Startar edge-simulator..."
echo "MODE=$MODE  (manual | auto | both)"
echo "MQTT=$MQTT_HOST:$MQTT_PORT topic=$MQTT_TOPIC"
if [ -n "$MQTT_USERNAME" ]; then
  echo "AUTH=aktiverad (användare='$MQTT_USERNAME')"
else
  echo "AUTH=inaktiverad (anonymt)"
fi

source .venv/bin/activate
python3 scripts/edge_simulator.py \
  --mode "$MODE" \
  --host "$MQTT_HOST" \
  --port "$MQTT_PORT" \
  --topic "$MQTT_TOPIC" \
  --device-id "esp32-sim"
