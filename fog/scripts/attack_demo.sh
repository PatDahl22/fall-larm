#!/bin/bash
#
# attack_demo.sh - simulerar en obehörig klient som försöker injicera
# falska larm via MQTT. Ska LYCKAS innan auth är aktiverat och
# MISSLYCKAS efter setup_mqtt_auth.sh har körts.
#
# Använd detta under demot för att visa varför MQTT-auth behövs.

set +e  # Vi vill se vad som händer även om mosquitto_pub failar

BROKER="${MQTT_HOST:-127.0.0.1}"
PORT="${MQTT_PORT:-1883}"
TOPIC="${MQTT_TOPIC:-fallarm/events}"

TS=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
PAYLOAD=$(cat <<EOF
{"device_id":"attacker-001","event":"fall_detected","severity":"high","pulse":120.0,"spo2":90.0,"temperature":38.5,"ts":"$TS"}
EOF
)

echo "===================================================="
echo "  SIMULERAR OBEHÖRIG KLIENT"
echo "===================================================="
echo "Broker:   $BROKER:$PORT"
echo "Topic:    $TOPIC"
echo "Payload:  $PAYLOAD"
echo "----------------------------------------------------"
echo "Försöker publicera UTAN credentials..."
echo ""

OUTPUT=$(mosquitto_pub -h "$BROKER" -p "$PORT" -t "$TOPIC" -m "$PAYLOAD" 2>&1)
EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
  echo "RESULTAT: Meddelandet gick igenom!"
  echo ""
  echo "Det betyder att vem som helst på nätverket kan skicka falska"
  echo "larm. Kör scripts/check_db.sh - 'attacker-001' dyker upp i DB:n."
  echo ""
  echo "Åtgärd: kör 'sudo bash scripts/setup_mqtt_auth.sh' för att"
  echo "aktivera autentisering och blockera den här typen av attack."
else
  echo "RESULTAT: Blockerad!"
  echo "Broker-svar:"
  echo "  $OUTPUT"
  echo ""
  echo "Det betyder att MQTT-auth fungerar - obehöriga klienter kan"
  echo "inte längre injicera falska larm. Bra jobbat."
fi

echo "===================================================="
exit 0
