#ifndef WIFI_H
#define WIFI_H

#include "esp_err.h"

/*
 * Initierar ESP32-C6 WiFi i station-mode och försöker ansluta till
 * SSID/lösenord från wifi_config.h. När ansluten sätts WIFI_CONNECTED_BIT
 * i system_events. Bitten clearas vid disconnect och sätts igen vid återansluten.
 *
 * Funktionen är icke-blockerande — den startar event-loopen och returnerar.
 * Andra moduler (MQTT, time sync) ska vänta på WIFI_CONNECTED_BIT innan
 * de gör anslutningar.
 */
esp_err_t wifi_init_sta(void);

#endif
