#ifndef MQTT_H
#define MQTT_H

#include <stddef.h>
#include "esp_err.h"

/*
 * Initierar och startar ESP-IDF:s MQTT-klient. Kräver att WIFI_CONNECTED_BIT
 * är satt innan anrop. När brokern är ansluten sätts MQTT_CONNECTED_BIT.
 *
 * Vid disconnect clearas biten och klienten försöker återansluta automatiskt
 * (esp-mqtt har inbyggd reconnect-logik).
 */
esp_err_t mqtt_start(void);

/*
 * Publicera en payload till MQTT_TOPIC_EVENTS. Returnerar message_id (>=0)
 * vid succé eller -1 vid fel. Tråd-säker — kan kallas från valfri task.
 */
int mqtt_publish_event(const char *payload, size_t len);

#endif
