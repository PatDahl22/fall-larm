#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/event_groups.h"
#include "freertos/queue.h"
#include "esp_log.h"
#include "esp_event.h"
#include "nvs_flash.h"

#include "main.h"
#include "accelerometer.h"
#include "led.h"
#include "button.h"
#include "buzzer.h"
#include "device_id.h"
#include "wifi.h"
#include "timesync.h"
#include "mqtt.h"
#include "publisher.h"
#include "crypto.h"
#include "dht11.h"

static const char *TAG = "MAIN";

EventGroupHandle_t system_events = NULL;
QueueHandle_t      fall_event_queue = NULL;

/*
 * Bootstrap-task: väntar på WIFI_CONNECTED_BIT och initierar sedan SNTP
 * och MQTT i ordning. Anledning till att det är en separat task istället
 * för i app_main: vi vill inte blockera app_main:s återkomst, vilket FreeRTOS
 * räknar med. Tasken självraderar efter init.
 */
static void bootstrap_task(void *arg) {
    xEventGroupWaitBits(
        system_events, WIFI_CONNECTED_BIT,
        pdFALSE, pdTRUE, portMAX_DELAY
    );
    ESP_LOGI("BOOTSTRAP", "WiFi anslutet — startar SNTP + MQTT");
    timesync_init();
    mqtt_start();
    vTaskDelete(NULL);
}

/*
 * Bootflödet:
 *   1. NVS init (krävs av WiFi).
 *   2. Skapa event-group + fall-event-kö.
 *   3. Logga device_id (cachas så framtida anrop är gratis).
 *   4. Starta sensor- och feedback-tasks (accelerometer, LED, buzzer, knapp).
 *      De kan köra direkt — om WiFi/MQTT är nere så blir konsekvensen bara
 *      att publisher-task tappar event tills uppkopplingen är tillbaka.
 *   5. Starta publisher-task (väntar på kö-event).
 *   6. Starta WiFi och bootstrap-task som tar SNTP+MQTT när WiFi är uppe.
 */
void app_main(void) {
    ESP_LOGI(TAG, "Fall-Larm edge-firmware startar");

    /* 1. NVS — krävs av WiFi */
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_LOGW(TAG, "NVS behöver erase + reinit");
        ESP_ERROR_CHECK(nvs_flash_erase());
        ESP_ERROR_CHECK(nvs_flash_init());
    }

    /* 2. Synkroniserings-primitiv */
    system_events    = xEventGroupCreate();
    fall_event_queue = xQueueCreate(8, sizeof(fall_event_t));
    if (system_events == NULL || fall_event_queue == NULL) {
        ESP_LOGE(TAG, "Kunde inte skapa event-group eller kö — kraschar");
        return;
    }

    /* 3. Initiera och logga vår identitet */
    device_id_init();                                /* genererar/laddar hemlig nyckel i NVS */
    ESP_LOGI(TAG, "Device: %s", device_id_get());

    /* 3b. Initiera Libsodium-kryptering. Om nyckel saknas/är default
     *     stoppar vi här — bättre att kraschla synligt än att skicka
     *     krypterad-med-default-nyckel. */
    if (crypto_init() != ESP_OK) {
        ESP_LOGE(TAG, "crypto_init failade — kontrollera crypto_config.h. Stannar.");
        return;
    }

    /* 4. Sensor- och feedback-tasks.
     *    dht11_init() körs synkront (blockerande 1,5 s) innan övriga tasks
     *    startas — sensorn måste stabilisera sig innan första läsning. */
    if (dht11_init() != ESP_OK) {
        ESP_LOGW(TAG, "dht11_init misslyckades — temperature rapporteras som null");
    } else {
        /* Testavläsning vid boot — bekräftar att sensorn svarar korrekt. */
        dht11_data_t test = {0};
        if (dht11_read(&test) == ESP_OK) {
            ESP_LOGI(TAG, "DHT11 OK — Temp: %.0f °C  Fukt: %.0f %%",
                     test.temperature_c, test.humidity);
        } else {
            ESP_LOGW(TAG, "DHT11 svarade inte vid boot-test — kolla kopplingen på GPIO %d",
                     DHT11_GPIO);
        }
    }

    xTaskCreate(accelerometer_task, "accel",     8192, NULL, 5, NULL);
    xTaskCreate(led_task,           "led",       4096, NULL, 4, NULL);
    xTaskCreate(buzzer_task,        "buzzer",    4096, NULL, 4, NULL);
    xTaskCreate(button_task,        "button",    4096, NULL, 3, NULL);

    /* 5. Publisher — väntar på kö-event */
    xTaskCreate(publisher_task,     "publisher", 8192, NULL, 5, NULL);

    /* 6. Nät-stack — wifi_init_sta() är icke-blockerande, bootstrap_task
     *    plockar upp resten när WIFI_CONNECTED_BIT sätts. */
    ESP_ERROR_CHECK(wifi_init_sta());
    xTaskCreate(bootstrap_task, "bootstrap", 4096, NULL, 4, NULL);
}
