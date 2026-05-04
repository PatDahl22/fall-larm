#ifndef DEVICE_ID_H
#define DEVICE_ID_H

/*
 * Returnerar enhetens ID-sträng som används i MQTT-payloaden under "device_id".
 * Genereras vid första anropet utifrån ESP32:s base-MAC och cachas sedan.
 * Format: "esp32-c6-XXXXXX" där XXXXXX är de 3 sista bytes av MAC:en i hex.
 *
 * Att använda MAC istället för en hårdkodad sträng gör att flera C6:or kan
 * köra samma firmware utan att kollidera i fog-hubbens device_id-kolumn.
 */
const char *device_id_get(void);

#endif
