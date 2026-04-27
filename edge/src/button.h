#ifndef BUTTON_H
#define BUTTON_H

#include "esp_err.h"

/*
 * Reset-knapp (extern, separat från BOOT-knappen på kortet).
 * BOOT på C6-DevKitC-1 sitter på GPIO 9 — använd inte den för applikationen.
 */
#define BUTTON_PIN 5

esp_err_t   button_init(void);
void        button_task(void *pvParameters);

#endif
