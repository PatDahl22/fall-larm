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

/* ── Fas C-1 + C-3: TLS/mTLS aktiverat ─────────────────────────────────── */
#define MQTT_BROKER_URI    "mqtts://192.168.0.67:8883"
#define MQTT_USERNAME      "edge-device"
#define MQTT_PASSWORD      "sensor-fallarm-2026"   /* används endast om MQTT_USE_MTLS=0 */
#define MQTT_TOPIC_EVENTS  "fallarm/events"

/* QoS 1 = "at least once" */
#define MQTT_QOS           1

/*
 * Fas C-3: Sätt MQTT_USE_MTLS=1 för att aktivera mTLS (per-enhet-certifikat).
 * Sätt till 0 för att falla tillbaka på TLS med lösenord (Fas C-1).
 *
 * Kräver att client.crt och client.key finns i edge/src/:
 *   cp fog/config/certs/devices/esp32-c6-01/client.crt edge/src/client.crt
 *   cp fog/config/certs/devices/esp32-c6-01/client.key edge/src/client.key
 */
#define MQTT_USE_MTLS      1

/*
 * CA-certifikat bäddas in av CMakeLists.txt (EMBED_TXTFILES).
 * ESP-IDF exponerar inbäddade filer som externa uint8_t-arrayer.
 *
 * ca.crt kopieras till edge/src/ från fog/config/certs/ca.crt
 * efter att gen_certs.sh har körts:
 *   cp fog/config/certs/ca.crt edge/src/ca.crt
 */
extern const uint8_t ca_crt_start[]     asm("_binary_ca_crt_start");
extern const uint8_t ca_crt_end[]       asm("_binary_ca_crt_end");

/*
 * Fas C-3: klientcertifikat och privat nyckel för mTLS.
 * Bäddas in av CMakeLists.txt — aktiva när MQTT_USE_MTLS=1.
 */
extern const uint8_t client_crt_start[] asm("_binary_client_crt_start");
extern const uint8_t client_crt_end[]   asm("_binary_client_crt_end");
extern const uint8_t client_key_start[] asm("_binary_client_key_start");
extern const uint8_t client_key_end[]   asm("_binary_client_key_end");

#endif
