#!/bin/bash
set -e

cd "$(dirname "$0")/.."

MODE="${1:-both}"

export MQTT_HOST=127.0.0.1
export MQTT_PORT=1883
export MQTT_TOPIC=fallarm/events

echo "Startar edge-simulator..."
echo "MODE=$MODE  (manual | auto | both)"
echo "MQTT=$MQTT_HOST:$MQTT_PORT topic=$MQTT_TOPIC"

source .venv/bin/activate
python3 scripts/edge_simulator.py \
  --mode "$MODE" \
  --host "$MQTT_HOST" \
  --port "$MQTT_PORT" \
  --topic "$MQTT_TOPIC" \
  --device-id "esp32-sim"
