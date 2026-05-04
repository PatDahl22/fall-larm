# Fas A — Retrospektiv

**Mål:** Ersätta Python-simulatorn med riktig ESP32-C6-hårdvara som publicerar
fall-events via MQTT till fog-hubben på Raspberry Pi.

## Slutresultat

- Edge-kod konsoliderad i `IoT-Fall_Larm-main/edge/` (11 C-filer i `src/`)
- ESP32-C6 bootar firmware:
  - Läser MAC-baserad enhets-ID (`esp32-c6-XXXXXX`)
  - Ansluter till WiFi (STA-mode med reconnect-logik)
  - Synkar tid via SNTP mot `pool.ntp.org`
  - Ansluter till Mosquitto-broker på Pi:n (`mqtt://192.168.0.67:1883`)
  - Autentiserar som `edge-device` med MQTT user/pass
  - Står redo att publicera när accelerometern triggar fall
- Fog-hubben på Pi:n tar emot publiceringar och sparar i SQLite

## Arkitektur efter Fas A

[I2C accelerometer]                           [Pi: Mosquitto broker]
       ↓                                              ↑
[accelerometer_task] → fall_event_queue → [publisher_task] ─MQTT→
       ↓                                              ↓
[FALL_DETECTED_BIT] → [LED + buzzer tasks]    [fog-service]
                                                      ↓
                                                  [SQLite]
[WiFi STA] → WIFI_CONNECTED_BIT → [bootstrap_task] → SNTP + MQTT init

---

## Problem & Lösningar — kronologiskt

### P1 — Splittrad kod i två repon

**Symptom:** Edge-koden låg i `C:\Users\nail-\ws\IoT-Fall_Larm\edge\` (med
ESP32-H2-firmware) medan fog-säkerhetsarbetet från skoldemot låg i
`C:\Users\nail-\ws\IoT-Fall_Larm-main\fog\`.

**Root cause:** Två parallella checkouter där olika delar av projektet hade
utvecklats vidare oberoende av varandra.

**Lösning:** Konsolidera till `-main`. Porta edge-koden dit och fortsätt allt
arbete i ett repo. Den gamla `IoT-Fall_Larm` lämnas som arkiv.

---

### P2 — ESP32-H2 saknar WiFi

**Symptom:** Tänkt edge-hårdvara (ESP32-H2) stödjer bara 802.15.4 (Thread/Zigbee)
och Bluetooth Low Energy. Ingen WiFi → kan inte nå MQTT-brokern över LAN.

**Root cause:** Datablad ej granskat innan inköp. Antagandet att "ESP32" alltid
har WiFi stämmer inte för H2-varianten.

**Lösning:** Beställ ESP32-C6-WROOM-1 (DevKitC-1). C6 stödjer 2.4 GHz WiFi 6,
BT 5, IEEE 802.15.4 på samma chip. Edge-koden ärvs oförändrad förutom att
nya WiFi/MQTT-moduler läggs till.

**Lärdom:** Verifiera connectivity-features (WiFi, BT, 802.15.4) i datablad
**innan** beställning av ESP32-variant. Variantbokstaven betyder mycket.

---

### P3 — COM-port stämde inte

**Symptom:** `pio run --target upload` failade med:
A fatal error occurred: Could not open COM8, the port is busy or doesn't exist.

**Root cause:** `platformio.ini` hade ärvt `upload_port = COM8` från H2-eran.
C6:n tilldelades COM10 av Windows (via CH343 USB-UART-bryggchip).

Två COM-portar dök upp när C6:n kopplades in:
-- **COM9** "Seriell USB-enhet" — C6:s inbyggda USB-Serial-JTAG (native)
-- **COM10** "USB-Enhanced-SERIAL CH343" — UART-bryggchip på dev-kitet

**Lösning:** Använd CH343-porten (COM10) för upload eftersom esptool kör via
UART. Uppdatera `platformio.ini`:

```ini
upload_port  = COM10
monitor_port = COM10
```

**Lärdom:** ESP32-C6 dev-kit exponerar två separata serial-interfaces. Skilj
på chipets native USB-CDC och UART-bryggans port — `esptool` förväntar sig
UART-bryggan.

---

### P4 — pioarduino IDE vs PlatformIO IDE konflikt

**Symptom:** Popup i VS Code: *"The PlatformIO IDE extension is also installed.
Both extensions cannot be active at the same time."*

**Root cause:** Båda extensionerna hade installerats parallellt — pioarduino
för C6-stödet, PlatformIO IDE som gammal default. De delar samma backend och
kollidera om project tasks och status-bar.

**Lösning:** Behåll **pioarduino IDE** (redan fungerande för C6). Inaktivera
eller avinstallera PlatformIO IDE.

---

### P5 — Boot-loop: firmware för stor för partition

**Symptom:** Efter första lyckade upload bootade C6:n i evig loop med felet:

E (286) esp_image: Image length 1071536 doesn't fit in partition length 1048576
E (287) boot: Factory app partition is not bootable
E (290) boot: No bootable app partitions in the partition table

**Root cause:** Default ESP-IDF-partition `SINGLE_APP` reserverar 1 MB
(0x100000) för applikationen. Vår firmware (ESP-IDF + WiFi-stack + lwIP +
mbedTLS + esp-mqtt + vår kod) är ~1.05 MB, vilket sprängde gränsen med
~22 KB.

**Lösningsförsök 1 (misslyckades):** Ändra `sdkconfig.defaults`:

diff

- CONFIG_PARTITION_TABLE_SINGLE_APP=y

++ CONFIG_PARTITION_TABLE_SINGLE_APP_LARGE=

Resultat: Boot-loopen kvarstod. Cachen `sdkconfig.esp32-c6-devkitc-1`
plockade inte upp ändringen.

**Lösningsförsök 2 (misslyckades):** Radera cachat sdkconfig så det
regenereras. Resultat: sdkconfig regenererades med rätt värden, men
`.pio/build/.../partition-table.bin` var fortfarande gammal — Ninja
ansåg den upp-to-date.

**Slutgiltig lösning:** Bypassa sdkconfig helt med custom partitions.csv +
explicit referens i platformio.ini:

**partitions.csv:**

```csv
# Name,     Type, SubType,  Offset,   Size,     Flags
nvs,        data, nvs,      0x9000,   0x6000,
phy_init,   data, phy,      0xf000,   0x1000,
factory,    app,  factory,  0x10000,  0x200000,
```

**platformio.ini:**

```ini
board_build.partitions  = partitions.csv
board_build.flash_size  = 8MB
board_upload.flash_size = 8MB
```

**sdkconfig.defaults:**

```ini
CONFIG_PARTITION_TABLE_CUSTOM=y
CONFIG_PARTITION_TABLE_CUSTOM_FILENAME="partitions.csv"
CONFIG_ESPTOOLPY_FLASHSIZE_8MB=y
```

Plus full clean innan rebuild:

```powershell
Remove-Item -Force sdkconfig.esp32-c6-devkitc-1
Remove-Item -Recurse -Force .pio
pio run --target erase
pio run
pio run --target upload
```

**Lärdom:** ESP-IDF partition-config är cache-känslig på flera nivåer
(sdkconfig + .pio + chip flash). Säkrast att ange partitioner explicit
i platformio.ini med `board_build.partitions` så det blir entydigt.

---

### P6 — PlatformIO CLI ej på PATH

**Symptom:** `pio --version` i PowerShell svarade med "command not recognized".

**Root cause:** Pioarduino installerar PlatformIO i sin egen virtuelle
miljö under `C:\Users\nail-\.platformio\penv\Scripts\` utan att lägga
till stigen på system-PATH.

**Lösning:** Lägg till till User-PATH:

```powershell
$pioPath = "$env:USERPROFILE\.platformio\penv\Scripts"
[Environment]::SetEnvironmentVariable(
  "PATH",
  "$([Environment]::GetEnvironmentVariable('PATH', 'User'));$pioPath",
  "User"
)
```

Stäng och öppna ny PowerShell. `pio --version` fungerar nu globalt.

**Fördel med CLI över VS Code-knappar:** Tydligare felmeddelanden, full
synlighet i build-output, lättare att skripta. VS Code används bara som
editor.

---

### P7 — MQTT: "Connection reset by peer"

**Symptom:** Efter att boot-loopen löstes anslöt C6:n till WiFi och SNTP,
men MQTT-anslutningen failade med:

E esp-tls: [sock=54] delayed connect error: Connection reset by peer
E transport_base: Failed to open a new connection: 32772
W MQTT: Frånkopplad från broker — esp-mqtt återansluter

`Test-NetConnection -ComputerName 192.168.0.67 -Port 1883` från Windows:

PingSucceeded:    True   ← Pi nås
TcpTestSucceeded: False  ← men port 1883 vägrar anslutning

**Root cause:** Mosquitto 2.0+ är secure-by-default — binder default till
`127.0.0.1` (localhost) bara, inte alla interfaces. På Pi:n verifierat
med:

```bash
sudo ss -tlnp | grep mosquitto
# LISTEN  127.0.0.1:1883
# LISTEN  [::1]:1883
```

Fungerade under skoldemot eftersom simulatorn körde **på Pi:n själv** och
använde loopback. C6:n på LAN nådde aldrig brokern.

**Lösning:** Konfigurera Mosquitto att lyssna på alla interfaces. Skapa
`/etc/mosquitto/conf.d/fallarm-listener.conf`:

listener 1883 0.0.0.0
allow_anonymous false
password_file /etc/mosquitto/fallarm_passwd

Ta bort gamla `fallarm-auth.conf` (innehållet konsoliderat i ny fil).
Restarta mosquitto. Verifiera:

```bash
sudo ss -tlnp | grep mosquitto
# LISTEN  0.0.0.0:1883   ← lyssnar nu på alla interfaces
```

**Lärdom:** Mosquitto 2.0+ kräver explicit listener-direktiv för
LAN-anslutningar. Dokumentera detta som krav i deployment-checklistan.

---

### P8 — Monitor scrollar för fort att läsa

**Symptom:** Boot-output (MAIN, WIFI, MQTT-rader) försvann ovanför skärmen
inom någon sekund. Bara accelerometer-rader syntes.

**Root cause:** `accelerometer_task` loggade X/Y/Z var 150:e ms = ~6 rader
per sekund. Boot-output (kanske 30 rader totalt) övertäcktes på <5 sekunder.

**Lösning:** Glesa loggningen utan att ändra sensor-sampling:

```c
static int log_counter = 0;
const int LOG_EVERY_N_SAMPLES = 33;  /* 33 * 150ms ~= 5s */

if (++log_counter >= LOG_EVERY_N_SAMPLES) {
    ESP_LOGI(TAG, "X:%.2f Y:%.2f Z:%.2f Total:%.2f", ...);
    log_counter = 0;
}
```

Sensor-sampling fortsätter på 150 ms (snabb fall-detektering). Loggning
sker var 5:e sekund (läsbar terminal).

**Tips:** Använd `pio device monitor | Tee-Object -FilePath logs\boot.log`
för att samtidigt spara till fil. Sedan filtrera med:

```powershell
Get-Content logs\boot.log | Select-String "MAIN|WIFI|MQTT|BOOTSTRAP"
```

---

### P9 — Multiple Monitor-instanser krockar om COM-port

**Symptom:** Vid återstart av Monitor: `Disconnected (PermissionError(13,
'Åtkomst nekad.'))`. Sedan oförutsägbar dansa mellan "Reconnecting" och
"Connected" utan att se output.

**Root cause:** Tidigare PlatformIO Monitor-processer hade inte släppt
COM10. Nya instanser kunde inte öppna porten.

**Lösning:** Döda kvarliggande processer innan ny Monitor:
powershell
Get-Process | Where-Object {
  $_.ProcessName -like "*platformio*"
} | Stop-Process -Force

**Tips:** Använd `Ctrl+C` för att avsluta Monitor (skickar SIGINT,
processen städar och släpper porten). Stäng inte bara terminalfönstret
— processen kan ligga kvar.

---

## Konfigurationsfiler — slutliga versioner

### edge/platformio.ini

```ini
[env:esp32-c6-devkitc-1]
platform        = https://github.com/Jason2866/platform-espressif32.git
board           = esp32-c6-devkitc-1
framework       = espidf
monitor_speed   = 115200
upload_speed    = 460800
upload_port     = COM10
monitor_port    = COM10

board_build.partitions  = partitions.csv
board_build.flash_size  = 8MB
board_upload.flash_size = 8MB

build_flags = -DCONFIG_FREERTOS_HZ=1000
```

### edge/partitions.csv

```csv
# Name,     Type, SubType,  Offset,   Size,     Flags
nvs,        data, nvs,      0x9000,   0x6000,
phy_init,   data, phy,      0xf000,   0x1000,
factory,    app,  factory,  0x10000,  0x200000,
```

### /etc/mosquitto/conf.d/fallarm-listener.conf (på Pi:n)

listener 1883 0.0.0.0
allow_anonymous false
password_file /etc/mosquitto/fallarm_passwd

---

## Reproduktion av hela byggcykeln

```powershell
# På Windows — bygg och flasha C6
cd C:\Users\nail-\ws\IoT-Fall_Larm-main\edge

# Konfigurera credentials (engångs)
copy src\wifi_config.h.example src\wifi_config.h
notepad src\wifi_config.h
# ↑ fyll i WIFI_SSID och WIFI_PASSWORD

# Bygg + flasha
pio run --target erase    # vid behov
pio run                   # bygg
pio run --target upload   # flasha

# Övervaka boot
pio device monitor | Tee-Object -FilePath logs\boot.log

# Filtrera viktiga rader
Get-Content logs\boot.log |
  Select-String "MAIN|WIFI|MQTT|BOOTSTRAP|TIMESYNC|PUBLISHER"
```

---

## Vad återstår — Fas B

Implementeras när hårdvarudelen är komplett verifierad:

1. **Libsodium**-kryptering av MQTT-payload på edge, dekryptering på fog
2. **Edge-buffer** i NVS så larm inte tappas vid WiFi/broker-bortfall
3. **SQLCipher** för krypterad fall-databas på Pi:n
4. **Data retention policy** — automatisk radering efter 90 dagar (GDPR)
5. **Backup-strategi** — daglig snapshot till extern krypterad lagring
6. **TLS** mellan edge och broker (port 8883, certifikat)
7. **fail2ban** mot brute-force på MQTT-auth
8. **Per-enhet-certifikat** (mTLS) istället för delade lösenord
9. **Signal-failure-tester** — verifiera buffer-beteende när broker är nere
