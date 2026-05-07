#ifndef DEVICE_ID_H
#define DEVICE_ID_H

#include <stdint.h>

/*
 * device_id_init() — anropas en gång i app_main(), efter nvs_flash_init().
 * Öppnar NVS och genererar en 32-byte hemlig nyckel om ingen finns sedan
 * tidigare. Nyckeln överlever omstarter (NVS-persistent).
 * Device-ID:t (MAC-baserat) kräver ingen NVS och påverkas inte.
 */
void device_id_init(void);

/*
 * Returnerar enhetens ID-sträng som används i MQTT-payloaden under "device_id".
 * Genereras vid första anropet utifrån ESP32:s base-MAC och cachas sedan.
 * Format: "esp32-c6-XXXXXX" där XXXXXX är de 3 sista bytes av MAC:en i hex.
 *
 * Att använda MAC istället för en hårdkodad sträng gör att flera C6:or kan
 * köra samma firmware utan att kollidera i fog-hubbens device_id-kolumn.
 */
const char *device_id_get(void);

/*
 * Kopierar den 32-byte hemliga nyckeln till out_key.
 * Kräver att device_id_init() har anropats först.
 * Nyckeln är avsedd för framtida HMAC-signering av MQTT-payload.
 */
void device_id_get_secret_key(uint8_t *out_key);

#endif
