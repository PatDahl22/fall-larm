#include "dht11.h"

#include <string.h>
#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "rom/ets_sys.h"   /* ets_delay_us */

static const char *TAG = "DHT11";

static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;

/* ─── Internt hjälp ────────────────────────────────────────────────────── */

/*
 * wait_for_level — väntar tills pinnen är på önskat nivå.
 * elapsed_us sätts till faktisk pulsbredd om icke-NULL.
 * Returnerar ESP_ERR_TIMEOUT om DHT11_TIMEOUT_US µs passerar.
 */
static esp_err_t wait_for_level(int level, int64_t *elapsed_us) {
    int64_t t = esp_timer_get_time();
    while (gpio_get_level(DHT11_GPIO) != level) {
        if ((esp_timer_get_time() - t) > DHT11_TIMEOUT_US) {
            if (elapsed_us) *elapsed_us = DHT11_TIMEOUT_US;
            return ESP_ERR_TIMEOUT;
        }
    }
    if (elapsed_us) *elapsed_us = esp_timer_get_time() - t;
    return ESP_OK;
}

/*
 * dht11_read_raw — läser 40 bitar från DHT11.
 *
 * Pinnen konfigureras som INPUT_OUTPUT_OD (open-drain) i dht11_init.
 * Det innebär att vi aldrig behöver byta GPIO-mode — vi skriver bara
 * 0 (drar ner linjen) eller 1 (släpper linjen, pull-up tar vid),
 * och kan läsa av nivån när som helst.
 *
 * Data-layout:
 *   [0] Fuktighet heltal   [1] Fuktighet decimal (DHT11 → alltid 0)
 *   [2] Temperatur heltal  [3] Temperatur decimal (DHT11 → alltid 0)
 *   [4] Checksumma
 */
static esp_err_t dht11_read_raw(uint8_t data[5]) {

    /* ── Fas 1: Startsignal — dra LOW i 18 ms, sedan släpp ─────────── */
    gpio_set_level(DHT11_GPIO, 0);
    ets_delay_us(18000);     /* ≥18 ms LOW — DHT11 vaknar */
    gpio_set_level(DHT11_GPIO, 1);
    ets_delay_us(40);        /* Kort paus — DHT11 tar över linjen */

    /* ── Fas 2–4: Tidskritisk bitläsning ───────────────────────────── */
    portENTER_CRITICAL(&s_mux);

    /* DHT11 svarar: LOW 80 µs */
    if (wait_for_level(0, NULL) != ESP_OK) {
        portEXIT_CRITICAL(&s_mux);
        return ESP_ERR_TIMEOUT;
    }
    /* DHT11 svarar: HIGH 80 µs */
    if (wait_for_level(1, NULL) != ESP_OK) {
        portEXIT_CRITICAL(&s_mux);
        return ESP_ERR_TIMEOUT;
    }
    /* Slut på bekräftelse */
    if (wait_for_level(0, NULL) != ESP_OK) {
        portEXIT_CRITICAL(&s_mux);
        return ESP_ERR_TIMEOUT;
    }

    /* Läs 40 bitar */
    memset(data, 0, 5);
    for (int i = 0; i < 40; i++) {
        /* Vänta på LOW→HIGH (start av bit, ~50 µs LOW-fas) */
        if (wait_for_level(1, NULL) != ESP_OK) {
            portEXIT_CRITICAL(&s_mux);
            return ESP_ERR_TIMEOUT;
        }
        /* Mät HIGH-pulsens längd: >40 µs = bit 1, annars bit 0 */
        int64_t pulse_us = 0;
        if (wait_for_level(0, &pulse_us) != ESP_OK) {
            portEXIT_CRITICAL(&s_mux);
            return ESP_ERR_TIMEOUT;
        }
        if (pulse_us > 40) {
            data[i / 8] |= (1 << (7 - (i % 8)));
        }
    }

    portEXIT_CRITICAL(&s_mux);

    /* ── Fas 5: Checksumma ──────────────────────────────────────────── */
    uint8_t csum = (uint8_t)(data[0] + data[1] + data[2] + data[3]);
    if (csum != data[4]) {
        ESP_LOGW(TAG, "Checksummafel: beräknad=0x%02X mottagen=0x%02X", csum, data[4]);
        return ESP_ERR_INVALID_CRC;
    }
    return ESP_OK;
}

/* ─── Publikt API ──────────────────────────────────────────────────────── */

esp_err_t dht11_init(void) {
    /*
     * INPUT_OUTPUT_OD (open-drain + läsbar) med intern pull-up.
     * Skriva 0 → drar ner linjen.
     * Skriva 1 → släpper linjen; pull-up håller den HIGH.
     * Vi behöver aldrig byta gpio_mode under körning.
     */
    gpio_config_t cfg = {
        .pin_bit_mask = (1ULL << DHT11_GPIO),
        .mode         = GPIO_MODE_INPUT_OUTPUT_OD,
        .pull_up_en   = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type    = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&cfg));
    gpio_set_level(DHT11_GPIO, 1);   /* Vila HIGH */

    /* DHT11 behöver ≥1 s uppstartstid */
    vTaskDelay(pdMS_TO_TICKS(1500));
    ESP_LOGI(TAG, "DHT11 initierad på GPIO %d (open-drain + pull-up)", DHT11_GPIO);
    return ESP_OK;
}

esp_err_t dht11_read(dht11_data_t *out) {
    if (!out) return ESP_ERR_INVALID_ARG;

    out->temperature_c = -1.0f;
    out->humidity      = -1.0f;

    uint8_t data[5];
    esp_err_t err = ESP_FAIL;

    for (int attempt = 1; attempt <= DHT11_MAX_RETRIES; attempt++) {
        err = dht11_read_raw(data);

        if (err == ESP_OK) {
            out->temperature_c = (float)data[2];
            out->humidity      = (float)data[0];
            ESP_LOGI(TAG, "Temp: %.0f °C  Fukt: %.0f %%",
                     out->temperature_c, out->humidity);
            return ESP_OK;
        }

        ESP_LOGW(TAG, "Läsförsök %d/%d misslyckades (%s)",
                 attempt, DHT11_MAX_RETRIES, esp_err_to_name(err));

        if (attempt < DHT11_MAX_RETRIES) {
            vTaskDelay(pdMS_TO_TICKS(1100));  /* DHT11 kräver ≥1 s vila */
        }
    }

    ESP_LOGE(TAG, "Alla %d läsförsök misslyckades — returnerar sentinel",
             DHT11_MAX_RETRIES);
    return err;
}
