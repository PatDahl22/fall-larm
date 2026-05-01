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
#include "crypto.h"
#include "nvs_buffer.h"

static const char *TAG = "PUBLISHER";

/* Publiceras i headern så mqtt.c kan skicka task-notifiering vid reconnect */
TaskHandle_t publisher_task_handle = NULL;

/* ─── Intern hjälp: bygger JSON + krypterar + publicerar ───────────── */

/*
 * Bygger JSON för en fall_event_t. Sentinel -1.0f i pulse/spo2/temperature
 * serialiseras som JSON null så fog-databasen får NULL i kolumnen.
 */
static int build_payload(const fall_event_t *evt, char *out, size_t out_size) {
    char pulse_buf[16], spo2_buf[16], temp_buf[16];

    if (evt->pulse < 0.0f)       { snprintf(pulse_buf, sizeof(pulse_buf), "null"); }
    else                         { snprintf(pulse_buf, sizeof(pulse_buf), "%.1f", evt->pulse); }

    if (evt->spo2 < 0.0f)        { snprintf(spo2_buf, sizeof(spo2_buf),  "null"); }
    else                         { snprintf(spo2_buf, sizeof(spo2_buf),  "%.1f", evt->spo2); }

    if (evt->temperature < 0.0f) { snprintf(temp_buf, sizeof(temp_buf), "null"); }
    else                         { snprintf(temp_buf, sizeof(temp_buf), "%.1f", evt->temperature); }

    return snprintf(out, out_size,
        "{\"device_id\":\"%s\",\"event\":\"%s\",\"severity\":\"%s\","
        "\"pulse\":%s,\"spo2\":%s,\"temperature\":%s,\"ts\":\"%s\"}",
        evt->device_id, evt->event, evt->severity,
        pulse_buf, spo2_buf, temp_buf, evt->ts);
}

/*
 * publish_one: krypterar ett event och publicerar det via MQTT.
 * Returnerar true vid framgång, false vid fel.
 * Förutsätter att MQTT_CONNECTED_BIT är satt av anroparen.
 */
static bool publish_one(const fall_event_t *evt) {
    char payload[512];
    unsigned char encrypted[512 + CRYPTO_OVERHEAD];

    int n = build_payload(evt, payload, sizeof(payload));
    if (n < 0 || n >= (int)sizeof(payload)) {
        ESP_LOGE(TAG, "Payload-bygge misslyckades (n=%d)", n);
        return false;
    }

    size_t enc_len = 0;
    if (crypto_encrypt((const unsigned char *)payload, (size_t)n,
                       encrypted, &enc_len) != 0) {
        ESP_LOGE(TAG, "Kryptering misslyckades — hoppar event");
        return false;
    }

    ESP_LOGI(TAG, "Publicerar: %s (%d→%d bytes cipher)", payload, n, (int)enc_len);
    int msg_id = mqtt_publish_event((const char *)encrypted, enc_len);
    return (msg_id >= 0);
}

/* ─── Flush: tömmer NVS-bufferten mot MQTT ─────────────────────────── */

/*
 * flush_nvs_buffer: publicerar alla buffrade events i ordning (FIFO).
 * Stannar direkt om MQTT_CONNECTED_BIT försvinner under körning.
 * Returnerar antalet lyckade publiceringer.
 */
static uint8_t flush_nvs_buffer(void) {
    uint8_t flushed = 0;
    fall_event_t buffered;

    while (nvs_buffer_count() > 0) {
        /* Avbryt om MQTT tappades mitt i flush */
        EventBits_t bits = xEventGroupGetBits(system_events);
        if (!(bits & MQTT_CONNECTED_BIT)) {
            ESP_LOGW(TAG, "MQTT tappades under NVS-flush — stannar (%u event kvar)",
                     nvs_buffer_count());
            break;
        }

        esp_err_t err = nvs_buffer_pop(&buffered);
        if (err == ESP_ERR_NOT_FOUND) {
            break;  /* tom */
        }
        if (err != ESP_OK) {
            ESP_LOGE(TAG, "nvs_buffer_pop fel: %s — hoppar slot", esp_err_to_name(err));
            continue;
        }

        ESP_LOGI(TAG, "Återsänder NVS-buffrat larm [%s] (%u kvar i buffer)",
                 buffered.ts, nvs_buffer_count());

        if (publish_one(&buffered)) {
            flushed++;
            /* Kort paus: ge broker tid att hantera PUBACK och undvik
             * att överflöda nätverket vid stora ackumulerade backloggar */
            vTaskDelay(pdMS_TO_TICKS(150));
        } else {
            /* Publish misslyckades — lägg tillbaka i buffer och försök igen
             * nästa gång MQTT_CONNECTED_BIT sätts */
            ESP_LOGW(TAG, "Publish misslyckades — lägger tillbaka i NVS");
            nvs_buffer_push(&buffered);
            break;
        }
    }

    if (flushed > 0) {
        ESP_LOGI(TAG, "NVS-flush klar: %u larm återsända", flushed);
    }
    return flushed;
}

/* ─── Huvud-task ───────────────────────────────────────────────────── */

void publisher_task(void *pvParameters) {
    /* Spara handle så mqtt.c kan skicka task-notifiering vid reconnect */
    publisher_task_handle = xTaskGetCurrentTaskHandle();

    /* Initiera NVS-bufferten — läser in eventuellt kvarliggande events
     * från förra körningen (t.ex. efter strömavstängning mitt i ett bortfall) */
    esp_err_t init_err = nvs_buffer_init();
    if (init_err != ESP_OK) {
        ESP_LOGE(TAG, "nvs_buffer_init misslyckades: %s — kör utan NVS-buffer",
                 esp_err_to_name(init_err));
        /* Fortsätter utan buffer — larmen kan tappas vid nätbortfall,
         * men bättre än att krascha hela tasken */
    }

    ESP_LOGI(TAG, "Publisher-task igång (NVS-buffer: %u events sedan förra start)",
             nvs_buffer_count());

    fall_event_t evt;

    while (1) {
        /* ── Steg 1: Rensa NVS-bufferten om MQTT är uppe ───────────── *
         * Körs vid varje loop-iteration. Om MQTT är nere returnerar
         * flush_nvs_buffer() direkt utan att blockera.                  */
        if ((xEventGroupGetBits(system_events) & MQTT_CONNECTED_BIT) &&
             nvs_buffer_count() > 0)
        {
            flush_nvs_buffer();
        }

        /* ── Steg 2: Vänta på nästa live-event från accelerometern ─── *
         * Om NVS-bufferten har events (MQTT var nere) poll:ar vi med    *
         * 500 ms timeout — annars blockerar vi för alltid och sparar CPU. */
        TickType_t wait_ticks = (nvs_buffer_count() > 0)
                                ? pdMS_TO_TICKS(500)
                                : portMAX_DELAY;

        /* Rensa eventuell task-notifiering från mqtt.c (MQTT reconnect).
         * Om notifieringen triggar xQueueReceive-timeoutet stegar vi
         * igenom loopen och når flush-steget ovan. */
        ulTaskNotifyTake(pdTRUE, 0);

        if (xQueueReceive(fall_event_queue, &evt, wait_ticks) != pdTRUE) {
            /* Timeout — loopa tillbaka för att kolla NVS-flush igen */
            continue;
        }

        /* ── Steg 3: Routa live-eventet ────────────────────────────── *
         * Snabbväg: MQTT ansluten OCH ingen backlog i NVS → publish direkt.
         * Annars → spara i NVS och fortsätt. Ordningen bevaras så: om vi
         * har NVS-events buffrade skickar vi dem FÖRE live-eventet (FIFO). */
        EventBits_t bits = xEventGroupGetBits(system_events);

        if ((bits & MQTT_CONNECTED_BIT) && nvs_buffer_count() == 0) {
            /* ─ Snabbväg: direkt-publicering ─ */
            if (!publish_one(&evt)) {
                /* MQTT-publicering misslyckades trots att biten var satt
                 * (race: disconnect just nu) — buffra istället */
                ESP_LOGW(TAG, "Direkt-publish misslyckades — buffrar i NVS");
                nvs_buffer_push(&evt);
            }
        } else {
            /* ─ MQTT nere eller backlog finns — buffra ─ */
            esp_err_t push_err = nvs_buffer_push(&evt);
            if (push_err == ESP_OK) {
                ESP_LOGW(TAG,
                    "MQTT ej tillgänglig → larm buffrat i NVS flash "
                    "(%u/%u slots använda). Publiceras vid återanslutning.",
                    nvs_buffer_count(), NVS_BUF_CAPACITY);
            } else {
                ESP_LOGE(TAG,
                    "NVS-push misslyckades (%s) OCH MQTT nere — larm TAPPAT!",
                    esp_err_to_name(push_err));
            }
        }
    }
}
