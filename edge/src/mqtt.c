#include "mqtt.h"

#include "esp_log.h"
#include "mqtt_client.h"

#include "main.h"
#include "mqtt_config.h"
#include "publisher.h"   /* publisher_task_handle — för xTaskNotifyGive vid reconnect */

static const char *TAG = "MQTT";
static esp_mqtt_client_handle_t client = NULL;

/*
 * Event-handler för esp-mqtt. Sätter/clearar MQTT_CONNECTED_BIT så
 * publisher_task kan synkronisera mot brokerns tillstånd.
 */
static void mqtt_event_handler(void *handler_args, esp_event_base_t base,
                               int32_t event_id, void *event_data)
{
    esp_mqtt_event_handle_t event = (esp_mqtt_event_handle_t)event_data;

    switch ((esp_mqtt_event_id_t)event_id) {
        case MQTT_EVENT_CONNECTED:
            ESP_LOGI(TAG, "Ansluten till broker som '%s'", MQTT_USERNAME);
            xEventGroupSetBits(system_events, MQTT_CONNECTED_BIT);
            /* Fas B-2: vakna publisher_task omedelbart så NVS-flush
             * startar utan att vänta på 500 ms poll-timeout. */
            if (publisher_task_handle != NULL) {
                xTaskNotifyGive(publisher_task_handle);
            }
            break;

        case MQTT_EVENT_DISCONNECTED:
            ESP_LOGW(TAG, "Frånkopplad från broker — esp-mqtt återansluter");
            xEventGroupClearBits(system_events, MQTT_CONNECTED_BIT);
            break;

        case MQTT_EVENT_PUBLISHED:
            ESP_LOGI(TAG, "PUBACK mottagen för msg_id=%d", event->msg_id);
            break;

        case MQTT_EVENT_ERROR:
            ESP_LOGE(TAG, "MQTT-fel: connect_return_code=%d",
                     event->error_handle->connect_return_code);
            if (event->error_handle->connect_return_code == MQTT_CONNECTION_REFUSE_NOT_AUTHORIZED) {
                ESP_LOGE(TAG, "  -> credentials avvisade. Kontrollera mqtt_config.h");
            }
            break;

        default:
            break;
    }
}

esp_err_t mqtt_start(void) {
    esp_mqtt_client_config_t cfg = {
        .broker.address.uri = MQTT_BROKER_URI,
        .credentials.username = MQTT_USERNAME,
        .credentials.authentication.password = MQTT_PASSWORD,
        .credentials.client_id = NULL,                 /* esp-mqtt genererar */
        .session.keepalive    = 30,
        .network.reconnect_timeout_ms = 5000,
    };

    client = esp_mqtt_client_init(&cfg);
    if (client == NULL) {
        ESP_LOGE(TAG, "esp_mqtt_client_init failade");
        return ESP_FAIL;
    }

    esp_mqtt_client_register_event(client, ESP_EVENT_ANY_ID,
                                   mqtt_event_handler, NULL);
    esp_err_t err = esp_mqtt_client_start(client);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_mqtt_client_start: %s", esp_err_to_name(err));
        return err;
    }

    ESP_LOGI(TAG, "MQTT-klient startad mot %s, topic '%s'",
             MQTT_BROKER_URI, MQTT_TOPIC_EVENTS);
    return ESP_OK;
}

int mqtt_publish_event(const char *payload, size_t len) {
    if (client == NULL) {
        ESP_LOGW(TAG, "Publish innan client startad — ignoreras");
        return -1;
    }
    int msg_id = esp_mqtt_client_publish(
        client,
        MQTT_TOPIC_EVENTS,
        payload,
        (int)len,
        MQTT_QOS,
        0  /* retain=0: larm är inte retained, varje är "live" */
    );
    if (msg_id < 0) {
        ESP_LOGE(TAG, "Publicering misslyckades");
    } else {
        ESP_LOGI(TAG, "Publicerat msg_id=%d (%d bytes)", msg_id, (int)len);
    }
    return msg_id;
}
