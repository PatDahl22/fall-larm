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
#if MQTT_USE_MTLS
            ESP_LOGI(TAG, "Ansluten till broker via mTLS (certifikat) som '%s'", MQTT_USERNAME);
#else
            ESP_LOGI(TAG, "Ansluten till broker via TLS (lösenord) som '%s'", MQTT_USERNAME);
#endif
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
            if (event->error_handle->error_type == MQTT_ERROR_TYPE_TCP_TRANSPORT) {
                /* TLS-handshake-fel loggas via esp-tls, men vi ger ett extra tips */
                ESP_LOGE(TAG, "  -> TCP/TLS-fel. Kontrollera att ca.crt matchar brokerns certifikat "
                              "och att MQTT_BROKER_URI pekar på rätt IP och port 8883");
            }
            break;

        default:
            break;
    }
}

esp_err_t mqtt_start(void) {
    /*
     * Fas C-1 + C-3: TLS / mTLS
     *
     * broker.verification.certificate — CA-cert verifierar broker-identitet.
     * Aktivt alltid (TLS och mTLS).
     *
     * credentials.authentication — väljs av MQTT_USE_MTLS (mqtt_config.h):
     *   0 → lösenord (Fas C-1)
     *   1 → klientcertifikat (Fas C-3, mTLS)
     *
     * Vid mTLS skickar C6 sitt certifikat under TLS-handshaken. Brokern
     * verifierar att det är signerat av samma CA och identifierar enheten
     * via cert-CN utan att lösenord behövs.
     */
    esp_mqtt_client_config_t cfg = {
        .broker = {
            .address.uri = MQTT_BROKER_URI,
            .verification = {
                /* CA-cert inbäddad via CMakeLists.txt EMBED_TXTFILES.
                 * mbedTLS verifierar att broker-cert är signerat av denna CA. */
                .certificate     = (const char *)ca_crt_start,
                .certificate_len = ca_crt_end - ca_crt_start,
            },
        },
        .credentials = {
            .username  = MQTT_USERNAME,
            .client_id = NULL,  /* esp-mqtt genererar baserat på MAC-adress */
#if MQTT_USE_MTLS
            /* Fas C-3: mTLS — klientcertifikat ersätter lösenord.
             * Filerna bäddas in från edge/src/client.crt och edge/src/client.key
             * (kopieras från fog/config/certs/devices/esp32-c6-01/ på Pi:n). */
            .authentication = {
                .certificate     = (const char *)client_crt_start,
                .certificate_len = client_crt_end - client_crt_start,
                .key             = (const char *)client_key_start,
                .key_len         = client_key_end - client_key_start,
            },
#else
            /* Fas C-1: TLS med lösenord */
            .authentication.password = MQTT_PASSWORD,
#endif
        },
        .session.keepalive            = 30,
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

#if MQTT_USE_MTLS
    ESP_LOGI(TAG, "MQTT-klient startad mot %s (mTLS), topic '%s'",
             MQTT_BROKER_URI, MQTT_TOPIC_EVENTS);
#else
    ESP_LOGI(TAG, "MQTT-klient startad mot %s (TLS), topic '%s'",
             MQTT_BROKER_URI, MQTT_TOPIC_EVENTS);
#endif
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
