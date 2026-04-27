#include "publisher.h"

#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/event_groups.h"
#include "freertos/queue.h"
#include "esp_log.h"

#include "main.h"
#include "mqtt.h"

static const char *TAG = "PUBLISHER";

/*
 * Bygger JSON för en fall_event_t. Sentinel -1.0f i pulse/spo2/temperature
 * blir JSON null så fog-databasen får NULL i kolumnen istället för -1.0.
 */
static int build_payload(const fall_event_t *evt, char *out, size_t out_size) {
    char pulse_buf[16], spo2_buf[16], temp_buf[16];

    if (evt->pulse < 0.0f)  { snprintf(pulse_buf, sizeof(pulse_buf), "null"); }
    else                    { snprintf(pulse_buf, sizeof(pulse_buf), "%.1f", evt->pulse); }

    if (evt->spo2 < 0.0f)   { snprintf(spo2_buf, sizeof(spo2_buf),  "null"); }
    else                    { snprintf(spo2_buf, sizeof(spo2_buf),  "%.1f", evt->spo2); }

    if (evt->temperature < 0.0f) { snprintf(temp_buf, sizeof(temp_buf), "null"); }
    else                         { snprintf(temp_buf, sizeof(temp_buf), "%.1f", evt->temperature); }

    return snprintf(out, out_size,
        "{\"device_id\":\"%s\",\"event\":\"%s\",\"severity\":\"%s\","
        "\"pulse\":%s,\"spo2\":%s,\"temperature\":%s,\"ts\":\"%s\"}",
        evt->device_id, evt->event, evt->severity,
        pulse_buf, spo2_buf, temp_buf, evt->ts);
}

void publisher_task(void *pvParameters) {
    fall_event_t evt;
    char payload[512];

    ESP_LOGI(TAG, "Publisher-task igång — väntar på fall-events");

    while (1) {
        /* Blockera tills accelerometer-tasken köar ett event */
        if (xQueueReceive(fall_event_queue, &evt, portMAX_DELAY) != pdTRUE) {
            continue;
        }

        ESP_LOGI(TAG, "Plockade event: device=%s ts=%s", evt.device_id, evt.ts);

        /* Vänta upp till 10 s på MQTT-anslutning. I Fas A kastar vi
         * eventet om brokern fortfarande är nere. Fas B buffrar i NVS. */
        EventBits_t bits = xEventGroupWaitBits(
            system_events, MQTT_CONNECTED_BIT,
            pdFALSE, pdTRUE, pdMS_TO_TICKS(10000)
        );

        if (!(bits & MQTT_CONNECTED_BIT)) {
            ESP_LOGW(TAG, "MQTT inte ansluten efter 10s — TAPPAR larm "
                          "(implementeras med buffer i Fas B)");
            continue;
        }

        int n = build_payload(&evt, payload, sizeof(payload));
        if (n < 0 || n >= (int)sizeof(payload)) {
            ESP_LOGE(TAG, "Payload-bygge failade eller för stort (n=%d)", n);
            continue;
        }

        ESP_LOGI(TAG, "Publicerar: %s", payload);
        mqtt_publish_event(payload, (size_t)n);
    }
}
