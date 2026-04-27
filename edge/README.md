# Edge — Fall-Larm firmware för ESP32-C6

Edge-sidan av Fall-Larm: läser accelerometern via I2C, kör 3-fas-falldetektering
i en FreeRTOS-task, och publicerar bekräftade larm via MQTT till fog-hubben på
Raspberry Pi.

> **Hårdvara just nu:** ESP32-C6-WROOM-1 (DevKitC-1), bytt från ESP32-H2 som
> saknade WiFi.

## Modulöversikt

| Modul | Ansvar |
| --- | --- |
| `main.c` / `main.h` | App entry, FreeRTOS-tasks, event-group, fall-event-kö |
| `accelerometer.c/h` | I2C-driver för MMA8452Q-typ sensor + 3-fas-detekteringsalgoritmen |
| `led.c/h` | Visuell larm-indikator (blink röd vid fall) |
| `buzzer.c/h` | Auditiv larm-indikator |
| `button.c/h` | Reset-knapp som rensar `FALL_DETECTED_BIT` |
| `device_id.c/h` | MAC-baserad enhets-ID (`esp32-c6-XXXXXX`) |
| `wifi.c/h` | Station-mode anslutning + reconnect-logik |
| `timesync.c/h` | SNTP mot pool.ntp.org så `ts` i payloaden blir korrekt |
| `mqtt.c/h` | esp-mqtt-klient, ansluter med credentials från `mqtt_config.h` |
| `publisher.c/h` | Plockar fall-events från kön, bygger JSON, anropar `mqtt_publish_event` |

## Konfigurera innan första flash

WiFi-credentials ligger i en gitignored fil. Kopiera mallen och fyll i:

```bash
cd edge/src
cp wifi_config.h.example wifi_config.h
# Öppna wifi_config.h, fyll i WIFI_SSID och WIFI_PASSWORD
```

MQTT-broker står i `mqtt_config.h`. Default är `mqtt://192.168.0.67:1883` —
uppdatera om Pi:n har annan IP. Credentials matchar fog/config/.env.sim
som kördes i skoldemot.

## Build & flash (PlatformIO)

```bash
cd edge
# Bygg (första gången hämtas ESP-IDF + toolchain — tar 5-15 min)
pio run

# Flasha (anslut C6 via USB-C, kontrollera COM-port)
pio run --target upload

# Följ seriell logg
pio device monitor
```

Om uppladdning failar med "no serial port" eller fel COM-nummer:

1. Kolla i Enhetshanteraren under "Portar (COM och LPT)"
2. Notera COM-numret för "USB Serial Device" eller "CH340"
3. Uppdatera `upload_port` och `monitor_port` i `platformio.ini`

## Förväntat boot-flöde i loggen

I (xxx) MAIN: Fall-Larm edge-firmware startar
I (xxx) DEVICE_ID: Device: esp32-c6-a1b2c3
I (xxx) ACCELEROMETER: Sensor aktiverad!
I (xxx) WIFI: Försöker ansluta till SSID 'mitt-natverk'
I (xxx) WIFI: Ansluten — IP: 192.168.0.45
I (xxx) BOOTSTRAP: WiFi anslutet — startar SNTP + MQTT
I (xxx) TIMESYNC: Startar SNTP mot pool.ntp.org
I (xxx) MQTT: MQTT-klient startad mot mqtt://192.168.0.67:1883, topic 'fallarm/events'
I (xxx) MQTT: Ansluten till broker som 'edge-device'
I (xxx) PUBLISHER: Publisher-task igång — väntar på fall-events
I (xxx) TIMESYNC: Tid synkad: 2026-04-27T10:30:45Z

## Trigga ett fall för test

Skaka armbandet (eller imitera fritt fall → impact → stillhet i 2s). I loggen:

I (xxx) ACCELEROMETER: Fas 1: fritt fall detekterat!
I (xxx) ACCELEROMETER: Fas 2: impact detekterat!
I (xxx) ACCELEROMETER: Fall bekraftat!
I (xxx) ACCELEROMETER: LARM! Fall detekterat!
I (xxx) ACCELEROMETER: Fall-event köat för publicering: device=esp32-c6-a1b2c3 ts=2026-04-27T10:31:12Z
I (xxx) PUBLISHER: Plockade event: device=esp32-c6-a1b2c3 ts=2026-04-27T10:31:12Z
I (xxx) PUBLISHER: Publicerar: {"device_id":"esp32-c6-a1b2c3","event":"fall_detected",...}
I (xxx) MQTT: Publicerat msg_id=1 (147 bytes)
I (xxx) MQTT: PUBACK mottagen för msg_id=1

På Pi:n ska samtidigt fog-loggen visa:

INFO | MqttAlarmClient | Meddelande mottaget på fallarm/events: {...}
INFO | AlarmService    | Larm sparat i databas
WARNING | AlarmService | FALL-LARM från esp32-c6-a1b2c3

Och `bash scripts/check_db.sh` på Pi:n ska visa raden överst.

## Pin-mappning (verifiera mot ditt kort)

Värdena är ärvda från ESP32-H2-versionen och kan behöva justeras för
C6-DevKitC-1:

| Funktion | GPIO | Notering |
| --- | --- | --- |
| I2C SDA | 12 | Verifiera mot accelerometer-modulens wiring |
| I2C SCL | 22 | Samma |
| LED | 2 | Den gröna externa LED:en. C6:s on-board RGB sitter på GPIO 8 (WS2812). |
| Knapp | 5 | Extern reset-knapp. Använd INTE GPIO 9 — det är BOOT på C6. |
| Buzzer | 1 | OBS: GPIO 1 kan vara UART-TX på vissa C6-varianter — testa, byt vid behov |

Pinnarna är `#define`-ade i respektive moduls header — bara att ändra och
kompilera om.

## Felsökning

**WiFi ansluter inte**
Kontrollera SSID/lösenord i `wifi_config.h`
C6 stöder bara 2.4 GHz WiFi 6 — säkerställ att routern broadcast:ar 2.4 GHz
Kolla `WIFI_AUTH_WPA2_PSK` matchar nätverkets autentisering

**MQTT failar med `not authorized`**
Brokern på Pi:n körs i auth-mode utan att `setup_mqtt_auth.sh` har körts
  → `sudo bash scripts/setup_mqtt_auth.sh` på Pi:n
Eller broker är i auth-mode men `mqtt_config.h` har fel credentials

**Publisher tappar event**
I Fas A kastar publisher_task event om MQTT är nere i 10s. Det är medvetet
  — Fas B lägger NVS-baserad buffer för att hålla larm under WiFi/broker-fail.

**Build failar med "esp_mac.h not found" eller liknande**
ESP-IDF-versionen är för gammal. Krävs IDF 5.1+. PlatformIO ska hämta rätt
  version via Jason2866-platformfork — försök `pio platform update`.
