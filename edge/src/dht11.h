#ifndef DHT11_H
#define DHT11_H

#include "esp_err.h"

/*
 * DHT11 — temperatur- och luftfuktighetssensor (single-wire protocol).
 *
 * Anslutning (ESP32-C6-DevKitC-1):
 *   VCC  → 3.3 V
 *   GND  → GND
 *   DATA → GPIO 4  (definieras nedan, kan ändras)
 *
 * GPIO 4 är valt för att inte krocka med:
 *   GPIO 1  — Buzzer
 *   GPIO 2  — LED
 *   GPIO 5  — Button
 *   GPIO 9  — BOOT (reserverad)
 *   GPIO 12 — I2C SDA (accelerometer)
 *   GPIO 22 — I2C SCL (accelerometer)
 *
 * DHT11-modulens inbyggda pull-up-motstånd (10 kΩ) räcker; inget externt
 * motstånd behövs om du använder ett breakout-board.
 *
 * Precision: ±2 °C, räckvidd 0–50 °C. Tillräcklig för att detektera
 * hypotermi/feber efter ett fall.
 *
 * Minsta avläsningsintervall: 1 sekund (DHT11-begränsning).
 * Fall-Larm läser sensorn vid varje bekräftat fall — frekvensen är ok.
 */

#define DHT11_GPIO          4       /* DATA-pinne, justera vid behov */
#define DHT11_TIMEOUT_US    200     /* Max väntetid per pulsfas (µs) */
#define DHT11_MAX_RETRIES   3       /* Antal omförsök vid timeout/checksumma-fel */

typedef struct {
    float temperature_c;   /* Celsius,  sentinel -1.0f om läsning misslyckades */
    float humidity;        /* % relativ luftfuktighet, sentinel -1.0f vid fel  */
} dht11_data_t;

/*
 * dht11_init — konfigurerar GPIO och låter sensorn stabilisera sig (1 s).
 * Anropas en gång från app_main innan första läsning.
 */
esp_err_t dht11_init(void);

/*
 * dht11_read — läser temperatur och luftfuktighet från sensorn.
 *
 * Tar ~20 ms (18 ms start-signal + bitläsning).
 * Försöker upp till DHT11_MAX_RETRIES gånger vid timeout eller checksummafel.
 *
 * Returnerar:
 *   ESP_OK             — lyckad läsning, *out är giltigt
 *   ESP_ERR_TIMEOUT    — sensorn svarade inte inom timeout
 *   ESP_ERR_INVALID_CRC — checksummafel (brus på datan)
 */
esp_err_t dht11_read(dht11_data_t *out);

#endif /* DHT11_H */
