#ifndef ACCELEROMETER_H
#define ACCELEROMETER_H

#include <stdbool.h>
#include "esp_err.h"

/*
 * I2C-pinnar. Original-värden från ESP32-H2-uppsättningen.
 * Verifiera mot ditt faktiska kort + sensor-wiring innan du flashar C6:n.
 * ESP32-C6-DevKitC-1 har GPIO 0-23 tillgängliga; SDA/SCL kan också flyttas
 * via I2C_NUM_0 på vilka GPIO som helst inom det intervallet.
 */
#define ACCEL_SDA_PIN    12
#define ACCEL_SCL_PIN    22

#define ACCEL_I2C_ADDR  0x1D
#define ACCEL_FALL_THRESHOLD    0.8f /* under 0.8g => fritt fall */
#define ACCEL_IMPACT_THRESHOLD  2.0f /* över 2.0g => impact */
#define ACCEL_STILL_THRESHOLD   1.2f /* under 1.2g => stilla */
#define ACCEL_STILL_DURATION_MS 2000

typedef struct {
    float x;
    float y;
    float z;
    float total;
} accel_data_t;


typedef enum {
    FALL_NONE = 0,
    FALL_PHASE1,
    FALL_PHASE2,
    FALL_CONFIRMED
} fall_state_t;

esp_err_t    accelerometer_init(void);
accel_data_t accelerometer_read(void);
bool         accelerometer_detect_fall(accel_data_t data);
void         accelerometer_task(void *pvParameters);
void         accelerometer_reset(void);

#endif
