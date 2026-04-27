#ifndef PUBLISHER_H
#define PUBLISHER_H

/*
 * Publisher-task: lyssnar på fall_event_queue, bygger JSON-payload och
 * skickar via mqtt_publish_event(). Om MQTT-bitten inte är satt än så
 * blockeras tasken på MQTT_CONNECTED_BIT (med timeout) — vid timeout
 * loggas larmet som "tappat" i Fas A. I Fas B buffrar vi det här istället.
 *
 * JSON-formatet är identiskt med vad fog/scripts/edge_simulator.py
 * producerar, så fog/src/mqtt_client.py kan parsa båda källorna utan ändring:
 *   {"device_id":"esp32-c6-XXXXXX","event":"fall_detected","severity":"high",
 *    "pulse":null,"spo2":null,"temperature":null,"ts":"..."}
 *
 * Pulse/spo2/temperature serialiseras som null tills sensorerna är på plats.
 */
void publisher_task(void *pvParameters);

#endif
