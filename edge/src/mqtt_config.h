#ifndef MQTT_CONFIG_H
#define MQTT_CONFIG_H

/*
 * MQTT-broker och credentials.
 *
 * Fas A:   mqtt://  port 1883 — klartext, lösenordsauth
 * Fas C-1: mqtts:// port 8883 — TLS, server-certifikat verifieras mot CA
 * Fas C-3: mqtts:// port 8883 — mTLS, per-enhet-certifikat (ersätter lösenord)
 *
 * Byt MQTT_BROKER_URI till Pi:ns LAN-IP: ssh patdahl@<IP>; ip addr
 *
 * TLS-certifikat bäddas in som C-arrayer via CMakeLists.txt EMBED_FILES.
 * Genereringsskript: fog/scripts/gen_certs.sh (CA + server)
 *                    fog/scripts/gen_device_cert.sh <device_id> (klient, Fas C-3)
 */

/* ── Fas C-1: TLS aktiverat ─────────────────────────────────────────────── */
#define MQTT_BROKER_URI    "mqtts://192.168.0.67:8883"
#define MQTT_USERNAME      "edge-device"
#define MQTT_PASSWORD      "sensor-fallarm-2026"
#define MQTT_TOPIC_EVENTS  "fallarm/events"

/* QoS 1 = "at least once" */
#define MQTT_QOS           1

/*
 * CA-certifikat bäddas in av CMakeLists.txt med EMBED_FILES.
 * ESP-IDF exponerar inbäddade filer som externa arrayer med dessa namn:
 *   _binary_ca_crt_start / _binary_ca_crt_end
 *
 * ca.crt ska kopieras till edge/src/ från fog/config/certs/ca.crt
 * efter att gen_certs.sh har körts:
 *   cp fog/config/certs/ca.crt edge/src/ca.crt
 */
extern const uint8_t ca_crt_start[]   asm("_binary_ca_crt_start");
extern const uint8_t ca_crt_end[]     asm("_binary_ca_crt_end");

/*
 * Fas C-3: klientcertifikat och nyckel för mTLS.
 * Kopieras till edge/src/ från fog/config/certs/devices/<device_id>.*
 * efter att gen_device_cert.sh har körts.
 *
 * Avkommentera när Fas C-3 är klar:
 *
 * extern const uint8_t client_crt_start[] asm("_binary_client_crt_start");
 * extern const uint8_t client_crt_end[]   asm("_binary_client_crt_end");
 * extern const uint8_t client_key_start[] asm("_binary_client_key_start");
 * extern const uint8_t client_key_end[]   asm("_binary_client_key_end");
 */

#endif
