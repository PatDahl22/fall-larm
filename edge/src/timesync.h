#ifndef TIMESYNC_H
#define TIMESYNC_H

/*
 * Synkroniserar systemtiden via SNTP mot pool.ntp.org.
 * Måste anropas EFTER att WiFi har anslutit. Funktionen är icke-blockerande
 * — den startar SNTP och returnerar, första sync händer asynkront inom
 * några sekunder.
 *
 * Tids-stämplar i MQTT-payloaden använder time(NULL) → ISO-8601, så de
 * blir bara korrekta efter att SNTP har synkat. Innan dess hamnar ts på
 * 1970-värden, vilket fog/databas accepterar men ser märkligt ut.
 */
void timesync_init(void);

#endif
