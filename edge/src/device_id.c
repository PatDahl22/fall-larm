#include "device_id.h"

#include <stdio.h>
#include <string.h>
#include "esp_mac.h"
#include "esp_log.h"
#include "esp_random.h"
#include "nvs_flash.h"
#include "nvs.h"

static const char *TAG = "DEVICE_ID";

#define NVS_NAMESPACE       "device"
#define NVS_KEY_SECRET      "secret_key"
#define SECRET_KEY_LENGTH   32

static char    s_cached_id[32]                  = {0};
static uint8_t s_secret_key[SECRET_KEY_LENGTH]  = {0};
static bool    s_key_ready                       = false;

/* ------------------------------------------------------------------ */
/* Intern hjälpfunktion: generera 32 slumpmässiga bytes via hw-RNG    */
/* ------------------------------------------------------------------ */
static void generate_secret_key(uint8_t *out_key)
{
    for (int i = 0; i < SECRET_KEY_LENGTH; i += 4) {
        uint32_t rand_val = esp_random();
        memcpy(out_key + i, &rand_val, 4);
    }
}

/* ------------------------------------------------------------------ */
/* device_id_init                                                      */
/* Anropas en gång i app_main(), efter nvs_flash_init().              */
/* ------------------------------------------------------------------ */
void device_id_init(void)
{
    nvs_handle_t handle;
    esp_err_t err = nvs_open(NVS_NAMESPACE, NVS_READWRITE, &handle);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "nvs_open misslyckades (%s) — hemlig nyckel saknas",
                 esp_err_to_name(err));
        return;
    }

    size_t key_len = SECRET_KEY_LENGTH;
    err = nvs_get_blob(handle, NVS_KEY_SECRET, s_secret_key, &key_len);

    if (err == ESP_ERR_NVS_NOT_FOUND) {
        generate_secret_key(s_secret_key);
        nvs_set_blob(handle, NVS_KEY_SECRET, s_secret_key, SECRET_KEY_LENGTH);
        nvs_commit(handle);
        ESP_LOGI(TAG, "Hemlig nyckel genererad och sparad i NVS");
    } else if (err == ESP_OK) {
        ESP_LOGI(TAG, "Hemlig nyckel laddad från NVS");
    } else {
        ESP_LOGE(TAG, "nvs_get_blob fel (%s)", esp_err_to_name(err));
        nvs_close(handle);
        return;
    }

    nvs_close(handle);
    s_key_ready = true;
}

/* ------------------------------------------------------------------ */
/* device_id_get                                                       */
/* MAC-baserat ID — cachas i minne, kräver ingen NVS.                 */
/* ------------------------------------------------------------------ */
const char *device_id_get(void)
{
    if (s_cached_id[0] != '\0') {
        return s_cached_id;
    }

    uint8_t mac[6] = {0};
    esp_err_t err = esp_read_mac(mac, ESP_MAC_WIFI_STA);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "Kunde inte läsa MAC (%s) — använder fallback",
                 esp_err_to_name(err));
        strncpy(s_cached_id, "esp32-c6-unknown", sizeof(s_cached_id) - 1);
        return s_cached_id;
    }

    snprintf(s_cached_id, sizeof(s_cached_id), "esp32-c6-%02x%02x%02x",
             mac[3], mac[4], mac[5]);
    ESP_LOGI(TAG, "Device ID: %s", s_cached_id);
    return s_cached_id;
}

/* ------------------------------------------------------------------ */
/* device_id_get_secret_key                                            */
/* Kopierar 32-byte nyckeln till out_key.                             */
/* ------------------------------------------------------------------ */
void device_id_get_secret_key(uint8_t *out_key)
{
    if (!s_key_ready) {
        ESP_LOGW(TAG, "device_id_init() har inte anropats — nyckel är noll");
    }
    memcpy(out_key, s_secret_key, SECRET_KEY_LENGTH);
}
