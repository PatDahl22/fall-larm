#include "device_id.h"

#include <stdio.h>
#include <string.h>
#include "esp_mac.h"
#include "esp_log.h"

static const char *TAG = "DEVICE_ID";
static char  cached_id[32] = {0};

const char *device_id_get(void) {
    if (cached_id[0] != '\0') {
        return cached_id;
    }

    uint8_t mac[6] = {0};
    esp_err_t err = esp_read_mac(mac, ESP_MAC_WIFI_STA);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "Kunde inte läsa MAC (%s) — använder fallback", esp_err_to_name(err));
        strncpy(cached_id, "esp32-c6-unknown", sizeof(cached_id) - 1);
        return cached_id;
    }

    snprintf(cached_id, sizeof(cached_id), "esp32-c6-%02x%02x%02x",
             mac[3], mac[4], mac[5]);
    ESP_LOGI(TAG, "Device ID: %s", cached_id);
    return cached_id;
}
