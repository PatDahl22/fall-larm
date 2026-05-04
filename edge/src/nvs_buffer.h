#ifndef NVS_BUFFER_H
#define NVS_BUFFER_H

/*
 * nvs_buffer — cirkulär fall-event-buffer i ESP32 NVS-flash
 * ──────────────────────────────────────────────────────────
 * Syfte (Fas B-2): om MQTT/WiFi är nere när ett fall detekteras ska larmet
 * aldrig tappas. Eventet sparas i flash och publiceras vid återanslutning.
 *
 * Design
 * ------
 * Namespace : "fl_buf"  (max 15 tecken i IDF:s NVS)
 * Nycklar   : "head"  (u8)  — index till äldsta ej-publicerat event
 *             "count" (u8)  — antal väntande events i bufferten
 *             "s00"–"s15"   — blob-kopia av fall_event_t (ett per slot)
 *
 * Cirkulär indexering:
 *   tail = (head + count) % NVS_BUF_CAPACITY
 *   push → skriv till slot[tail], count++
 *   pop  → läs från slot[head], head = (head+1)%CAP, count--
 *
 * Trådsäkerhet: INTE trådsäker — anropas bara från publisher_task.
 *
 * Kapacitet: 16 events (~2 KB flash för blobs, väl inom NVS-partitionen).
 * Om bufferten är full loggas ett fel och det äldsta eventet skrivs över
 * ("drop oldest") — ett fullständigt nätbortfall i >16 fall är osannolikt,
 * men vi väljer säkerhet framför risk för oändlig growth.
 */

#include <stdint.h>
#include "esp_err.h"
#include "main.h"   /* fall_event_t */

#define NVS_BUF_CAPACITY  16   /* max antal buffrade fall-events */

/*
 * nvs_buffer_init
 * Öppnar NVS-namespacet och läser in head/count från flash.
 * Måste anropas en gång innan push/pop — typiskt i publisher_task:s setup.
 * Returnerar ESP_OK eller ett NVS-felkod.
 */
esp_err_t nvs_buffer_init(void);

/*
 * nvs_buffer_push
 * Sparar ett fall-event i nästa lediga slot och committar till flash.
 * Om bufferten är full skrivs det äldsta eventet över och en varning loggas.
 * Returnerar ESP_OK vid framgång.
 */
esp_err_t nvs_buffer_push(const fall_event_t *evt);

/*
 * nvs_buffer_pop
 * Läser och tar bort det äldsta event ur bufferten.
 * Returnerar ESP_ERR_NOT_FOUND om bufferten är tom, annars ESP_OK.
 */
esp_err_t nvs_buffer_pop(fall_event_t *evt_out);

/*
 * nvs_buffer_count
 * Returnerar antalet events som väntar i bufferten (0 = tom).
 */
uint8_t nvs_buffer_count(void);

/*
 * nvs_buffer_clear
 * Nollställer head + count i flash (används vid fabriksåterställning/test).
 */
void nvs_buffer_clear(void);

#endif /* NVS_BUFFER_H */
