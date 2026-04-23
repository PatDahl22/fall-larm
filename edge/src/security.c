#include "security.h"
#include <string.h>
#include <stdio.h>
#include "esp_log.h"
#include "nvs_flash.h"
#include "nvs.h"
#include "esp_random.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"  


// static const char *TAG = "SECURITY";
 

#define NVS_NAMESPACE   "storage"
#define NVS_KEY_ID      "device_id"
#define NVS_KEY_SECRET  "secret_key"
 
static char     s_device_id[DEVICE_ID_LENGTH];
static uint8_t  s_secret_key[SECRET_KEY_LENGTH];
 
// generera Device ID 
static void generate_device_id(char *out_id)
{
    // Genererar ett enkelt ID baserat 
    uint32_t rand_val = esp_random();
    snprintf(out_id, DEVICE_ID_LENGTH, "DEV-%08X", rand_val);
}
 
// generera hemlig nyckeel
static void generate_secret_key(uint8_t *out_key)
{
    for (int i = 0; i < SECRET_KEY_LENGTH; i += 4) {
        uint32_t rand_val = esp_random();
        memcpy(out_key + i, &rand_val, 4);
    }
}
 

void security_init(void)
{

    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);

    nvs_handle_t handle;
    err = nvs_open(NVS_NAMESPACE, NVS_READWRITE, &handle);
    ESP_ERROR_CHECK(err);

    size_t id_len = DEVICE_ID_LENGTH;
    err = nvs_get_str(handle, NVS_KEY_ID, s_device_id, &id_len);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        generate_device_id(s_device_id);
        nvs_set_str(handle, NVS_KEY_ID, s_device_id);
        ESP_LOGI("SECURITY", "Device ID genererat: %s", s_device_id);
    } else {
        ESP_ERROR_CHECK(err);
        ESP_LOGI("SECURITY", "Device ID laddat: %s", s_device_id);
    }

    size_t key_len = SECRET_KEY_LENGTH;
    err = nvs_get_blob(handle, NVS_KEY_SECRET, s_secret_key, &key_len);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        generate_secret_key(s_secret_key);
        nvs_set_blob(handle, NVS_KEY_SECRET, s_secret_key, SECRET_KEY_LENGTH);
        ESP_LOGI("SECURITY", "Hemlig nyckel genererad.");
    } else {
        ESP_ERROR_CHECK(err);
        ESP_LOGI("SECURITY", "Hemlig nyckel laddad.");
    }

    nvs_commit(handle);
    nvs_close(handle);
}


void security_get_device_id(char *out_id)
{
    memcpy(out_id, s_device_id, DEVICE_ID_LENGTH);
}
 

void security_get_key(uint8_t *out_key)
{
    memcpy(out_key, s_secret_key, SECRET_KEY_LENGTH);
}