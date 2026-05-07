# Fall-Larm — IoT-baserat fallvarningssystem

Ett inbyggt IoT-system som detekterar fall i realtid och larmar via en lokal fog-hubb. Byggd med ESP32-C6 (edge), Raspberry Pi (fog) och ett komplett säkerhetslager från chip till databas.

---

## Systemarkitektur

```
[ESP32-C6 armband]
  • MMA8452Q accelerometer (I2C)
  • 3-fas falldetektering (FreeRTOS)
  • XChaCha20 krypterad payload (libsodium)
  • NVS-buffer — håller larm vid nätverksavbrott
        |
        | MQTT/TLS port 8883
        | mTLS — per-enhet-certifikat
        ↓
[Mosquitto broker — Raspberry Pi]
  • fail2ban — skyddar mot brute-force
        |
        ↓
[Python fog-service — Raspberry Pi]
  • Dekrypterar payload (libsodium)
  • Validerar och loggar larm
  • Sparar i SQLCipher-databas (AES-256)
  • Körs som systemd-tjänst
```

---

## Vad som är implementerat

### Fas A — Edge-hårdvara (ESP32-C6)
- ESP32-C6-WROOM-1 (WiFi 6, BT 5, IEEE 802.15.4)
- FreeRTOS-tasks: accelerometer, publisher, LED, buzzer, button
- 3-fas falldetektering: fritt fall → impact → stillhet
- MAC-baserad enhets-ID (`esp32-c6-XXXXXX`)
- WiFi STA-mode med automatisk återanslutning
- SNTP-tidssynkning mot `pool.ntp.org`
- MQTT-autentisering med användarnamn/lösenord

### Fas B — Datasäkerhet och robusthet
- **B-1** Libsodium XChaCha20-Poly1305: alla MQTT-payloads krypteras på edge och dekrypteras på fog
- **B-2** NVS-buffer (16 platser i flash): larm sparas lokalt om MQTT/WiFi är nere, skickas automatiskt när anslutningen återupprättas
- **B-3** SQLCipher AES-256: databasen på Pi:n är fullständigt krypterad — en stulen disk läcker inga larmdata
- **B-3** Data retention: automatisk radering efter 90 dagar (GDPR)
- **B-3** Daglig krypterad backup

### Fas C — Säkerhet i transit
- **C-1** TLS (port 8883): all MQTT-trafik krypteras, ESP32-C6 verifierar broker-certifikatet mot intern CA
- **C-2** fail2ban: automatisk IP-bannning efter 5 misslyckade inloggningsförsök på 120 sekunder
- **C-3** mTLS: varje enhet har ett unikt CA-signerat certifikat — en komprometterad enhet kan revokeras utan att påverka övriga

### Live-verifierat (2026-05-03)
Hela kedjan testad med fysisk hårdvara:
```
ESP32-C6 → WiFi → MQTT/TLS (8883) → Mosquitto → fog-service → SQLCipher
```
- Fall detekterat på riktig C6, larm sparat i databasen
- NVS-buffer verifierad: larm tappades inte när TLS låg nere

---

## Projektstruktur

```
IoT-Fall_Larm/
├── edge/                        # ESP32-C6 firmware (ESP-IDF + PlatformIO)
│   ├── src/
│   │   ├── main.c               # FreeRTOS-tasks, event-group, kö
│   │   ├── accelerometer.c/h    # I2C-driver + 3-fas-detektering
│   │   ├── mqtt.c/h             # esp-mqtt med TLS/mTLS
│   │   ├── publisher.c/h        # Plockar kö, krypterar, publicerar
│   │   ├── nvs_buffer.c/h       # Offline-buffer i NVS-flash
│   │   ├── device_id.c/h        # MAC-baserad ID
│   │   ├── wifi.c/h             # WiFi STA + reconnect
│   │   ├── timesync.c/h         # SNTP
│   │   ├── led.c/h              # Visuell larmindikator
│   │   ├── buzzer.c/h           # Auditiv larmindikator
│   │   └── button.c/h           # Reset-knapp
│   ├── platformio.ini
│   └── partitions.csv           # Custom 2 MB app-partition
│
├── fog/                         # Raspberry Pi fog-service
│   ├── src/
│   │   ├── main.py              # Startpunkt
│   │   ├── alarm_service.py     # Larmlogik
│   │   ├── database.py          # SQLCipher-integration
│   │   └── mqtt_client.py       # MQTT-subscriber
│   ├── scripts/
│   │   ├── gen_certs.sh         # Skapar CA + server-certifikat
│   │   ├── gen_device_cert.sh   # Skapar per-enhet-certifikat
│   │   ├── setup_tls.sh         # Aktiverar TLS på Mosquitto
│   │   ├── setup_mtls.sh        # Aktiverar mTLS på Mosquitto
│   │   ├── setup_fail2ban.sh    # Installerar fail2ban-jail
│   │   ├── run_demo.sh          # Startar fog-service
│   │   ├── check_db.sh          # Visar senaste larm i databasen
│   │   └── edge_simulator.py    # Simulerar ESP32 (utan hårdvara)
│   └── config/
│       ├── .env                 # MQTT-host, TLS-paths, DB-nyckel, krypto-nyckel
│       ├── mosquitto/           # Mosquitto-konfigurationer (TLS, mTLS)
│       ├── fail2ban/            # fail2ban-filter och jail
│       └── certs/               # CA, server-certifikat, per-enhet-certifikat
│
└── docs/
    ├── architecture.md
    ├── data-handling.md
    ├── fas-c-sammanfattning.md
    ├── live-verifiering-2026-05-03.md
    ├── end-to-end-problem-och-losningar.md
    └── security/
```

---

## Hårdvara

| Komponent | Modell | Status |
|---|---|---|
| Edge-processor | ESP32-C6-WROOM-1 (DevKitC-1) | ✅ Aktiv |
| Accelerometer | MMA8452Q (I2C) | ✅ Ansluten |
| Fog-hubb | Raspberry Pi Zero 2 W | ✅ Aktiv |
| Temperatursensor | DS18B20 | Förberedd |
| Pulsoximeter | MAX30102 | Ej implementerad |
| RGB LED | 5050 SMD | ✅ Ansluten |
| Knapp | Momentanknapp | ✅ Ansluten |

### Pin-mappning (ESP32-C6-DevKitC-1)

| Funktion | GPIO |
|---|---|
| I2C SDA | 12 |
| I2C SCL | 22 |
| LED | 2 |
| Knapp | 5 |
| Buzzer | 1 |

---

## Installation och uppstart

### 1. Edge-firmware (Windows + PlatformIO)

```powershell
cd edge

# Kopiera och fyll i WiFi-credentials (gitignorerad)
copy src\wifi_config.h.example src\wifi_config.h
notepad src\wifi_config.h

# Bygg och flasha (ESP32-C6 ansluten via USB-C)
pio run
pio run --target upload

# Följ seriell logg
pio device monitor
```

**OBS:** Vid första bygget laddas ESP-IDF och toolchain ner — ta 5–15 min.
Kontrollera COM-port i Enhetshanteraren om upload misslyckas (`upload_port` i `platformio.ini`).

### 2. Fog-service och certifikat (Raspberry Pi)

```bash
# Klona repot på Pi:n
cd ~/projekt/IoT-Fall_Larm

# Skapa Python-miljö
cd fog
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Generera CA + server-certifikat
bash scripts/gen_certs.sh

# Kopiera CA-certifikat till edge (för firmware-kompilering)
cp config/certs/ca.crt ../edge/src/ca.crt

# Aktivera TLS på Mosquitto (port 8883)
bash scripts/setup_tls.sh

# (Valfritt) Aktivera mTLS
bash scripts/gen_device_cert.sh fog-hub
bash scripts/gen_device_cert.sh esp32-c6-01
bash scripts/setup_mtls.sh

# (Valfritt) Aktivera fail2ban
bash scripts/setup_fail2ban.sh
```

### 3. Konfigurera fog/.env

```bash
# Redigera fog/config/.env
MQTT_HOST=192.168.0.67        # Pi:ns IP-adress
MQTT_PORT=8883                 # TLS-port
MQTT_TLS_CAFILE=config/certs/ca.crt
FALLARM_DB_KEY=<32-byte hex>  # Kör: openssl rand -hex 32
FALLARM_CRYPTO_KEY=<samma nyckel som i edge/src/crypto_config.h>
```

### 4. Starta fog-service

```bash
cd fog
python3 -m src.main
```

Som systemd-tjänst:
```bash
sudo systemctl start fallarm-fog.service
sudo systemctl status fallarm-fog.service
journalctl -u fallarm-fog.service -f
```

### 5. Testa systemet

```bash
# Kontrollera databas (på Pi:n, från fog-mappen)
bash scripts/check_db.sh

# Simulera larm utan hårdvara
python scripts/edge_simulator.py \
  --port 8883 \
  --tls-cafile config/certs/ca.crt \
  --username edge-device \
  --password sensor-fallarm-2026
```

---

## Säkerhetsöversikt

| Hot | Skydd | Status |
|---|---|---|
| Avlyssning på nätverket | TLS krypterar all MQTT-trafik | ✅ Fas C-1 |
| MITM-attack (fejkad broker) | Certifikatverifiering mot intern CA | ✅ Fas C-1 |
| Brute-force på inloggning | fail2ban bannr IP efter 5 fel / 120 s | ✅ Fas C-2 |
| Obehörig enhet ansluter | mTLS — CA-signerat per-enhet-certifikat | ✅ Fas C-3 |
| Payload-avlyssning | XChaCha20-Poly1305 (libsodium) | ✅ Fas B-1 |
| Data läcker vid disktjuv | SQLCipher AES-256 | ✅ Fas B-3 |
| Larm tappas vid nätverksavbrott | NVS-buffer (16 platser i flash) | ✅ Fas B-2 |
| Gammal data (GDPR) | Automatisk radering efter 90 dagar | ✅ Fas B-3 |
| Komprometterad enhet | Revokera enhetens certifikat (CRL) | 🔜 Fas D-2 |

---

## Nästa steg — Fas D

- **D-1** Topic-ACL: begränsa varje enhet till exakt rätt MQTT-topics (write/read-only)
- **D-2** Certifikatrevokering (CRL): blockera komprometterade enheter direkt utan att vänta på certifikats utgång
- **D-3** Rate-limiting per klient: skydda broker mot message-flooding
- **D-4** HMAC-signering av payload: bevisa att meddelanden inte modifierats i transit

---

## Känd begränsning

Fog-servicen ansluter internt till Mosquitto på `127.0.0.1` (port 1883) om den kör på samma Pi som brokern. För fullt mTLS bör fog-klienten också konfigureras med klientcertifikat och port 8883. Puls (SpO2) och temperatur skickas som `null` i v1 — sensorerna är förberedda men inte integrerade.

---

## Team

- Pattaravarat Dahl
- Ossian Petermann
- Mahdi Ahmadi
- Enes Caner Geyve
- Rasmus Söberg

---

## Dokumentation

- `docs/architecture.md` — Systemarkitektur (C4, topologi, komponentdiagram)
- `docs/data-handling.md` — Dataflöde och lagringsstruktur
- `docs/fas-c-sammanfattning.md` — Säkerhetsimplementation Fas C i detalj
- `docs/live-verifiering-2026-05-03.md` — Verifieringsprotokoll med fysisk hårdvara
- `docs/end-to-end-problem-och-losningar.md` — Felsökning och lärdomar
- `docs/security/` — Hotmodell, säkerhetskrav, arkitektur
