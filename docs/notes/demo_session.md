# Demo Session – Fall-Larm (Fog Hub + Systemd)

## Syfte
Denna session dokumenterar implementation och demo av fog-hubben
(Raspberry Pi) i Fall-Larm projektet.

---

## Vad som implementerades

### Fog Hub (Raspberry Pi)
- Python backend (modulär struktur)
- MQTT subscriber
- SQLite databas
- Alarmhantering
- Loggning
- Signalhantering (SIGINT/SIGTERM)

---

### MQTT
- Mosquitto broker installerad
- Topic: `fallarm/events`
- Publish/Subscribe testat
- Simulerad ESP32 via script

---

### Databas
- SQLite
- Tabell: alarms
- Sparar:
  - device_id
  - event
  - severity
  - sensordata
  - timestamp

---

### Scripts
- run_demo.sh → startar hubben
- publish_test_alarm.sh → simulerar larm
- check_db.sh → visar data

---

## Systemd Service

Fog hub körs som Linux-tjänst:

- Service: fallarm-fog.service
- Startar automatiskt
- Restart vid fel
- Loggar via journalctl

---

### Viktiga kommandon

### Starta:
sudo systemctl start fallarm-fog.service

### Status:
sudo systemctl status fallarm-fog.service

### Loggar:
journalctl -u fallarm-fog.service -f

### Stoppa:
sudo systemctl stop fallarm-fog.service

### Demo-flöde
- Kontrollera att service kör
- Visa loggar live
- Skicka testlarm
- Visa databas
- Stoppa service (clean shutdown)

### Vad är simulerat
- ESP32 (ersatt av script)
- Sensorvärden (mock data)
- MQTT utan TLS
- SQLite okrypterad

### Vad fungerar
- End-to-end flöde
- MQTT kommunikation
- Databaslagring
- Processhantering
- Clean shutdown

### Vad saknas (framtid)
- Riktig ESP32 integration
- TLS (MQTT säkerhet)
- SQLCipher (kryptering)
- System deployment förbättringar
- Mobilapp / UI

