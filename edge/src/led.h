#ifndef LED_H
#define LED_H

#include "esp_err.h"

/*
 * On-board RGB LED på ESP32-C6-DevKitC-1 styrs via WS2812 på GPIO 8 (RGB-LED:n
 * du ser märkt "RGB" på kortet). För enkel demo kan en extern LED + motstånd
 * kopplas på t.ex. GPIO 2 — håll här samma pin som H2-versionen för att
 * minimera diff. Justera om du flyttar.
 */
#define LED_PIN 2

esp_err_t   led_init(void);
void        led_blink_red(void);
void        led_off(void);
void        led_task(void *pvParameters);
void        led_reset(void);

#endif
