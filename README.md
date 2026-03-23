# IoT-Fall_Larm

Ett IoT-baserat fall-larmssystem som kombinerar embedded system (ESP32) och en fog-hubb (Raspberry Pi) för att detektera fall och hantera larm i realtid.

## Översikt

Systemet är uppbyggt enligt en Edge–Fog-arkitektur:

- Edge (ESP32) samlar in sensordata och detekterar fall
- Fog (Raspberry Pi) tar emot data, bearbetar och lagrar lokalt
- Kommunikation sker via MQTT

Målet är att skapa ett robust system som fungerar även utan internet.

---

## Arkitektur

ESP32 (Edge)
↓
MQTT (Mosquitto)
↓
Raspberry Pi (Fog Hub)
↓
SQLite Database

---

## Demo (Fog Hub)

Denna demo fokuserar på fog-lagret (Raspberry Pi).

### Funktioner

- Tar emot MQTT-meddelanden (fallarm/events)
- Validerar JSON payload
- Sparar larm i SQLite-databas
- Loggar i realtid
- Hanterar clean shutdown (SIGINT / SIGTERM)

---

## ⚙️nstallation

### 1. Gå till fog-mappen

```bash
	cd fog

### 2. Skapa virtual environment

```bash
	python3 -m venv .venv
	source .venv/bin/activate

### 3. Installera dependencies

```bash
	pip install -r requirements.txt

### Kör 

```bash 
	scripts/run_demo.sh

### Testa systemet
Skicka testlarm

```bash
        bash scripts/publish_test_alarm.sh

### Kontrollera databas

```bash
        bash scripts/check_db.sh

## Projektstruktur

IoT-Fall_Larm/
├── edge/        # ESP32 (embedded system)
├── fog/         # Raspberry Pi hub (demo)
│   ├── src/
│   ├── scripts/
│   ├── database/
│   └── config/
├── shared/      # Protokoll & schema
├── docs/        # Dokumentation
└── tests/

## Implementerat

- MQTT-kommunikation
- Fog hub i Python
- SQLite databas
- End-to-end dataflöde (simulerad ESP32)
- Processhantering i Linux
- Signalhantering (clean shutdown)

## Begränsningar

- ESP32 är simulerad via script
- MQTT körs utan TLS
- Databasen är inte krypterad
- Ingen autentisering

## Framtida arbete

- Integration med riktig ESP32
- TLS (säker MQTT)
- Krypterad databas (SQLCipher)
- Mobilapplikation
- Analys

---

## Team
- Pattaravarat Dahl
- Ossian Petermann
- Mahdi Ahmadi
- Enes Caner Geyve
- Rasmus Söberg

## Dokumentation

- Systemarkitektur: docs/architecture.md
- Datahantering: docs/data-handling.md
- Demo: docs/demo/fog_demo.md

---

## Sammanfattning

Detta projekt demonstrerar hur ett IoT-system kan byggas med fokus på:

- Robusthet
- Realtidsbearbetning
- Lokal lagring
- Modulär arkitektur

Systemet är designat för att kunna skalas och integreras med riktig hårdvara.

### Hårdvarukomponenter
Följande hårdvarukomponenter ingår i systemet:
- ESP32 H2 - ingår
- Raspberry Pi zero 2 W - ingår
- Temperatursensor: DS18B20 digital sensor - ingår
- Accelerometer: 3-axlig accelerometer MMA8452Q - ingår ej
- Pulsoximeter: MAX30102 - ingår ej
- GPS-modul
- WiFi / Bluetooth-modul - inbyggt i ESP32, Pi zero
- Analog knapp: 2st Tryckknapp momentan - Ingår iaf en.
- RGB LED: 5050 SMD LED - Ingår
- RFID/NFC: RFID-RC522 - Ingår ej (Men vi har en)
- SD-kort
- Induktionsladdare
- Mikrofon
- Högtalare

