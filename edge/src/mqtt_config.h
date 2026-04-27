#ifndef MQTT_CONFIG_H
#define MQTT_CONFIG_H

/*
 * MQTT-broker och credentials. Värdena nedan matchar fog-hubbens
 * setup_mqtt_auth.sh som vi körde under skoldemot.
 *
 * Brokerns IP — uppdatera till Pi:ns LAN-IP. ssh patdahl@<IP>; ip addr.
 * Topic — samma som simulatorn använder så fog-koden inte behöver ändras.
 *
 * Credentials är samma "demo-värdiga" lösenord som ligger i fog/config/.env.sim:
 *   user = edge-device
 *   pass = sensor-fallarm-2026
 *
 * I Fas B byter vi ut password mot per-enhet-certifikat (mTLS) så varje
 * fysisk C6:a har unik identitet.
 */

#define MQTT_BROKER_URI    "mqtt://192.168.0.67:1883"
#define MQTT_USERNAME      "edge-device"
#define MQTT_PASSWORD      "sensor-fallarm-2026"
#define MQTT_TOPIC_EVENTS  "fallarm/events"

/* QoS 1 = "at least once" — bra balans för larm: viktigt att de kommer fram,
 * acceptabelt med duplicat (fog är idempotent på id-nivå om vi använder en) */
#define MQTT_QOS           1

#endif
