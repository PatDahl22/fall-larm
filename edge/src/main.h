#ifndef MAIN_H
#define MAIN_H

#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/queue.h"

extern EventGroupHandle_t system_events;
extern QueueHandle_t      fall_event_queue;

#define FALL_DETECTED_BIT     BIT0
#define SYSTEM_RESET_BIT      BIT1
#define WIFI_CONNECTED_BIT    BIT2
#define MQTT_CONNECTED_BIT    BIT3

/*
 * Ett bekräftat fall som ska skickas vidare till fog/hubben.
 * Pulse, spo2 och temperature är -1.0f tills sensorerna är inkopplade.
 * Edge-firmware för MoSCoW-must-have v1 läser bara accelerometern.
 */
typedef struct {
    char  device_id[32];
    char  event[32];
    char  severity[16];
    float pulse;
    float spo2;
    float temperature;
    char  ts[32];     /* ISO-8601 UTC, t.ex. "2026-04-27T10:30:45Z" */
} fall_event_t;

#endif
