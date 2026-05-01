#include "nvs_buffer.h"

#include <stdio.h>
#include <string.h>
#include "esp_log.h"
#include "nvs.h"
#include "nvs_flash.h"

#include "main.h"   /* fall_event_t */

static const char *TAG          = "NVS_BUFFER";
static const char *NVS_NS       = "fl_buf";
static const char *KEY_HEAD     = "head";
static const char *KEY_COUNT    = "count";

/* Aktuellt state (speglas i NVS) */
static nvs_handle_t s_handle    = 0;
static uint8_t      s_head      = 0;
static uint8_t      s_count     = 0;
static bool         s_init_done = false;

/* ─── Hjälpfunktioner ──────────────────────────────────────────────── */

/* Bygger slot-nyckel "s00"–"s15" i buf (minst 4 bytes). */
static void slot_key(uint8_t index, char *buf) {
    snprintf(buf, 4, "s%02u", (unsigned)(index % NVS_BUF_CAPACITY));
}

/* Committar head + count till NVS. Returnerar esp_err_t. */
static esp_err_t commit_meta(void) {
    esp_err_t err;

    err = nvs_set_u8(s_handle, KEY_HEAD, s_head);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "nvs_set_u8 head: %s", esp_err_to_name(err));
        return err;
    }
    err = nvs_set_u8(s_handle, KEY_COUNT, s_count);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "nvs_set_u8 count: %s", esp_err_to_name(err));
        return err;
    }
    err = nvs_commit(s_handle);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "nvs_commit: %s", esp_err_to_name(err));
    }
    return err;
}

/* ─── Publik API ───────────────────────────────────────────────────── */

esp_err_t nvs_buffer_init(void) {
    if (s_init_done) {
        return ESP_OK;
    }

    esp_err_t err = nvs_open(NVS_NS, NVS_READWRITE, &s_handle);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "nvs_open \"%s\": %s", NVS_NS, esp_err_to_name(err));
        return err;
    }

    /* Läs head och count från flash — kan returnera ESP_ERR_NVS_NOT_FOUND
     * vid första körningen, vilket är OK: vi börjar då på 0. */
    err = nvs_get_u8(s_handle, KEY_HEAD, &s_head);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        s_head = 0;
    } else if (err != ESP_OK) {
        ESP_LOGE(TAG, "nvs_get_u8 head: %s", esp_err_to_name(err));
        return err;
    }

    err = nvs_get_u8(s_handle, KEY_COUNT, &s_count);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        s_count = 0;
    } else if (err != ESP_OK) {
        ESP_LOGE(TAG, "nvs_get_u8 count: %s", esp_err_to_name(err));
        return err;
    }

    /* Sanity-check mot korrupt NVS (t.ex. ofullständig write vid ström-bortfall) */
    if (s_count > NVS_BUF_CAPACITY) {
        ESP_LOGW(TAG, "NVS count=%u > kapacitet=%u — nollställer bufferten",
                 s_count, NVS_BUF_CAPACITY);
        s_head  = 0;
        s_count = 0;
        commit_meta();
    }

    s_init_done = true;

    if (s_count > 0) {
        ESP_LOGI(TAG, "NVS-buffer öppnad — %u uppskjutna larm återfunna i flash",
                 s_count);
    } else {
        ESP_LOGI(TAG, "NVS-buffer öppnad — tom");
    }

    return ESP_OK;
}

esp_err_t nvs_buffer_push(const fall_event_t *evt) {
    if (!s_init_done) {
        ESP_LOGE(TAG, "push anropat utan init — ignoreras");
        return ESP_ERR_INVALID_STATE;
    }

    if (s_count >= NVS_BUF_CAPACITY) {
        /* Buffert full — skriv över äldsta ("drop oldest" policy).
         * Alternativ vore "drop newest" men vi prioriterar att rädda
         * så många larm som möjligt — det äldsta är minst sannolikt
         * att personalen fortfarande agerar på. */
        ESP_LOGW(TAG, "NVS-buffer full (%u slots) — äldsta larm skrivs över!",
                 NVS_BUF_CAPACITY);
        s_head  = (uint8_t)((s_head + 1) % NVS_BUF_CAPACITY);
        s_count = NVS_BUF_CAPACITY - 1;
    }

    uint8_t tail = (uint8_t)((s_head + s_count) % NVS_BUF_CAPACITY);
    char key[4];
    slot_key(tail, key);

    esp_err_t err = nvs_set_blob(s_handle, key, evt, sizeof(fall_event_t));
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "nvs_set_blob slot %s: %s", key, esp_err_to_name(err));
        return err;
    }

    s_count++;
    err = commit_meta();
    if (err != ESP_OK) {
        /* Meta-commit failade — dra tillbaka count-ökning i minnet */
        s_count--;
        return err;
    }

    ESP_LOGI(TAG, "Push → slot %s | buffert: %u/%u", key, s_count, NVS_BUF_CAPACITY);
    return ESP_OK;
}

esp_err_t nvs_buffer_pop(fall_event_t *evt_out) {
    if (!s_init_done) {
        ESP_LOGE(TAG, "pop anropat utan init");
        return ESP_ERR_INVALID_STATE;
    }

    if (s_count == 0) {
        return ESP_ERR_NOT_FOUND;
    }

    char key[4];
    slot_key(s_head, key);

    size_t size = sizeof(fall_event_t);
    esp_err_t err = nvs_get_blob(s_handle, key, evt_out, &size);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "nvs_get_blob slot %s: %s", key, esp_err_to_name(err));
        return err;
    }
    if (size != sizeof(fall_event_t)) {
        ESP_LOGE(TAG, "Blob i slot %s har fel storlek: %u vs %u",
                 key, (unsigned)size, (unsigned)sizeof(fall_event_t));
        /* Hoppa över det korrupta slottet */
        s_head  = (uint8_t)((s_head + 1) % NVS_BUF_CAPACITY);
        s_count--;
        commit_meta();
        return ESP_ERR_INVALID_SIZE;
    }

    s_head  = (uint8_t)((s_head + 1) % NVS_BUF_CAPACITY);
    s_count--;
    err = commit_meta();
    if (err != ESP_OK) {
        /* Meta-commit failade — dra tillbaka ändringarna i minnet */
        s_head  = (uint8_t)((s_head - 1 + NVS_BUF_CAPACITY) % NVS_BUF_CAPACITY);
        s_count++;
        return err;
    }

    ESP_LOGI(TAG, "Pop ← slot %s | buffert: %u/%u kvar", key, s_count, NVS_BUF_CAPACITY);
    return ESP_OK;
}

uint8_t nvs_buffer_count(void) {
    return s_count;
}

void nvs_buffer_clear(void) {
    if (!s_init_done) {
        return;
    }
    s_head  = 0;
    s_count = 0;
    commit_meta();
    ESP_LOGI(TAG, "NVS-buffer nollställd");
}
