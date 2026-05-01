#ifndef PUBLISHER_H
#define PUBLISHER_H

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

/*
 * Publisher-task (Fas B-2: NVS-buffer + robusthet)
 * ─────────────────────────────────────────────────
 * Lyssnar på fall_event_queue från accelerometer_task och publicerar
 * krypterade larm via MQTT. Flödeslogik:
 *
 *   1. FLUSH: om MQTT_CONNECTED_BIT satt och NVS-buffer ej tom →
 *      tömmer bufferten i FIFO-ordning (äldst larm först).
 *
 *   2. RECEIVE: blockerar på fall_event_queue med 500 ms timeout när
 *      NVS har events (för att kunna loop:a flush), annars portMAX_DELAY.
 *
 *   3. ROUTE: om MQTT uppe och NVS tom → direkt-publish (snabbväg).
 *             annars → nvs_buffer_push() och en varning loggas.
 *
 * Vid MQTT_EVENT_CONNECTED skickar mqtt.c en task-notifiering till
 * publisher_task_handle för att omedelbart vakna tasken och starta
 * NVS-flush utan att vänta på 500 ms poll-timeout.
 *
 * JSON-formatet är identiskt med fog/scripts/edge_simulator.py:
 *   {"device_id":"esp32-c6-XXXXXX","event":"fall_detected","severity":"high",
 *    "pulse":null,"spo2":null,"temperature":null,"ts":"..."}
 */

/*
 * Handle publiceras för att mqtt.c ska kunna skicka xTaskNotifyGive()
 * vid reconnect. Sätts av publisher_task vid start (NULL = ej igång).
 */
extern TaskHandle_t publisher_task_handle;

void publisher_task(void *pvParameters);

#endif /* PUBLISHER_H */
