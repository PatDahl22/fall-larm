#!/bin/bash
set -e

cd "$(dirname "$0")/.."

TOPIC="fallarm/events"
HOST="${MQTT_HOST:-127.0.0.1}"
PORT="${MQTT_PORT:-1883}"
USERNAME="${MQTT_USERNAME:-edge-device}"
PASSWORD="${MQTT_PASSWORD:-sensor-fallarm-2026}"
TS=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

PAYLOAD=$(cat <<EOF
{"device_id":"esp32-demo","event":"fall_detected","severity":"high","pulse":88,"spo2":97,"temperature":36.8,"ts":"$TS"}
EOF
)

echo "Publicerar testlarm till $TOPIC ($HOST:$PORT)"
echo "$PAYLOAD"

mosquitto_pub -h "$HOST" -p "$PORT" \
    -u "$USERNAME" -P "$PASSWORD" \
    -t "$TOPIC" -m "$PAYLOAD"

echo "Klart"
