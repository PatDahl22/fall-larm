# Fall-Larm — Live Demo-manus: Fas A + B
**Publik:** Lärare / examinator  
**Beräknad tid:** ~20 minuter  
**Format:** Live demo med terminal + seriell monitor + Pi-ssh

---

## Konventioner

| Symbol | Betydelse |
|--------|-----------|
| 🗣️ **[Säg]** | Exakt vad du säger högt |
| ⌨️ **[Kör]** | Kommando du skriver i terminal |
| 👁️ **[Visa]** | Vad examinator ser på skärmen |
| 💡 **[Varför]** | Kopplingen till kursmoment — säg det! |
| ⚠️ **[Om det går fel]** | Fallback om något krånglar |

---

## Uppställning innan du börjar

**Windows (din laptop):**
- VS Code öppen med `IoT-Fall_Larm-main/edge/src/` synlig i Explorer
- PowerShell redo i `C:\Users\nail-\ws\IoT-Fall_Larm-main\edge\`
- C6 inkopplad via USB, firmware flashad

**Raspberry Pi (separat terminal via SSH):**
```bash
ssh pi@192.168.0.67
cd ~/IoT-Fall_Larm-main/fog
source .venv/bin/activate
```

**Förbered två terminalsplit på Pi:**
- **Vänster:** fog-service (`python src/main.py`)
- **Höger:** live DB-koll + mosquitto-kommandon

**Testa en gång i förväg:** Trigga ett fall → verifiera att det syns i DB.

---

## SCEN 0 — Intro (2 min)

🗣️ **[Säg]**
> "Fall-Larm är ett IoT-system för att detektera fall hos äldre bärare.
> Armbandet — ESP32-C6 — läser accelerometern, detekterar fallet och
> skickar ett krypterat larm till hubben som är en Raspberry Pi.
> Pi:n sparar larmet i en lokal databas — hela kedjan fungerar utan internet.
>
> Idag kör jag igenom tre lager: Fas A är pipeline-grunden, Fas B-1 lägger
> till kryptering, och Fas B-2 visar att ett fall aldrig kan tappas
> ens om nätverket kraschar mitt i."

👁️ **[Visa]** — Rita snabbt på whiteboard eller visa som bild:
```
[ESP32-C6] →(MQTT krypterat)→ [Pi: Mosquitto] → [fog-service] → [SQLite]
```

---

## SCEN 1 — Fas A: Pipeline och hårdvara (6 min)

### 1a. Hårdvarubeslut — H2 → C6

🗣️ **[Säg]**
> "Jag vill börja med ett beslut som kostade mig tid men lärde mig något
> viktigt om embedded-hårdvara.
>
> Ursprungsplanen var ESP32-H2 — det är en ESP32-variant, den verkar
> rimlig. Men när jag börjar implementera WiFi-stacken hittar jag
> inga `esp_wifi`-symboler i ESP-IDF. Granskar databladet: H2 har
> 802.15.4 och BLE, men **ingen WiFi-radio**. Variantbokstaven på
> en ESP32 avgör vilka radiogränssnitt som faktiskt finns.
>
> Lösningen var att beställa C6 — samma chip-familj men med WiFi 6,
> BT 5 och 802.15.4. All C-kod portades utan ändringar."

💡 **[Varför]**
> "Det här är ett klassiskt embedded-problem: datablad måste läsas,
> inte produktnamnet. Att jag dokumenterade felet, root cause och lösningen
> visar att jag kan felsöka systematiskt — inte bara gissa."

👁️ **[Visa]** — Peka på `fas-a-retrospective.md` i VS Code, scrolla till P1.

---

### 1b. Boot-flöde live — C6 startar

⌨️ **[Kör]** — PowerShell:
```powershell
cd C:\Users\nail-\ws\IoT-Fall_Larm-main\edge
pio device monitor | Tee-Object -FilePath logs\demo.log
```

👁️ **[Visa]** — Serien scrollar. Filtrera mentalt (eller peka på rader):

```
I (xxx) MAIN:       Fall-Larm edge-firmware startar
I (xxx) MAIN:       Device: esp32-c6-XXXXXX
I (xxx) WIFI:       Ansluter till SSID: [ditt-nät]
I (xxx) WIFI:       IP-adress: 192.168.0.xx
I (xxx) TIMESYNC:   NTP-synk klar: 2026-05-01T10:30:00Z
I (xxx) MQTT:       Ansluten till broker som 'edge-device'
I (xxx) PUBLISHER:  Publisher-task igång
```

🗣️ **[Säg]**
> "Lägg märke till ordningen: NVS init → event-group → WiFi → SNTP →
> MQTT. Det är ett medvetet bootflöde. SNTP måste vara klart innan MQTT
> för att timestamps i larmen ska vara korrekta UTC-tider.
> bootstrap_task hanterar detta asynkront — den väntar på WiFi-biten
> och initierar resten utan att blockera main-tråden."

💡 **[Varför]**
> "Det här visar FreeRTOS-design: event groups som synkroniseringsprimitiv
> mellan tasks, inte polling-loopar. Varje task har ett väldefinierat
> ansvar."

⚠️ **[Om WiFi-raden uteblir]**
> Kontrollera att rätt SSID/lösenord finns i `wifi_config.h`.
> Säg: "Credentials är separerade från koden av säkerhetsskäl —
> det är ett designval, inte ett misstag."

---

### 1c. Falldetektering live

🗣️ **[Säg]**
> "Falldetekteringen kör en 3-fas-algoritm: fritt fall → impact → stillhet.
> Alla tre faser måste inträffa i ordning för att ett fall ska bekräftas.
> Det minskar falsklarm — att tappa telefonen triggar inte larm
> om armbandsbäraren sedan rör sig igen."

⌨️ **[Kör]** — Lyft C6 snabbt och låt den falla kontrollerat ~20 cm mot ett
mjukt underlag (eller simulera genom att skaka kraftigt → abrupt stopp).

👁️ **[Visa]** — I serialmonitorn:
```
I (xxx) ACCELEROMETER: Fas 1: fritt fall detekterat!
I (xxx) ACCELEROMETER: Fas 2: impact detekterat!
I (xxx) ACCELEROMETER: Fall bekraftat!
I (xxx) ACCELEROMETER: LARM! Fall detekterat!
I (xxx) PUBLISHER:     Publicerar: {"device_id":"esp32-c6-...","event":"fall_detected"...}
```

🗣️ **[Säg]**
> "Och nu händer det intressanta — larmet åker iväg krypterat via MQTT.
> Låt oss titta på vad Pi:n tar emot."

---

### 1d. Pi tar emot — fog-service + SQLite

👁️ **[Visa]** — SSH till Pi, terminal med fog-service:
```
2026-05-01 10:31:05 | INFO | AlarmService | Fall mottaget: device=esp32-c6-XXXXXX ts=2026-05-01T10:31:04Z severity=high
2026-05-01 10:31:05 | INFO | Database     | Sparat larm id=7
```

⌨️ **[Kör]** — Pi, höger terminal:
```bash
sqlite3 fog/database/fallarm.db "SELECT id, device_id, ts, severity FROM alarms ORDER BY id DESC LIMIT 3;"
```

👁️ **[Visa]**
```
7|esp32-c6-XXXXXX|2026-05-01T10:31:04Z|high
```

💡 **[Varför]**
> "Det här är hela Fas A i ett kommando: riktig hårdvara → MQTT →
> fog-service i Python → SQLite-rad. Ingen simulator."

---

## SCEN 2 — Fas B-1: Kryptering (5 min)

🗣️ **[Säg]**
> "Fas A visar att pipeline fungerar. Men om vi lyssnar på MQTT-trafiken
> med en vanlig sniffer ser vi larmen i klartext. Det är oacceptabelt
> för hälsodata.
>
> Fas B-1 introducerar end-to-end-kryptering med Libsodium secretbox —
> XChaCha20-Poly1305. Det är vad som körs på chippet just nu."

### 2a. Hotet — sniffer ser ingenting

⌨️ **[Kör]** — Pi:
```bash
mosquitto_sub -h localhost -p 1883 \
  -u edge-device -P [lösenord] \
  -t "fallarm/events" | xxd | head -5
```

🗣️ **[Säg]**
> "Jag triggar ett fall nu — titta på vad sniffern ser."

*Trigga fall på C6*

👁️ **[Visa]** — binär soppa i terminalen:
```
00000000: 0000 0000 0000 0000 0000 0000 0000 0000  ................
00000010: 0000 0000 0000 0000 7a8b 3f1c 2d9e 5a11  ........z.?.-Z.
...
```

🗣️ **[Säg]**
> "185 bytes binärt brus. En angripare som sitter på samma nätverk
> kan se att ett meddelande skickades, men inte vad det innehåller.
> Inte enhets-ID, inte tidsstämpel, ingenting.
>
> Notera att XChaCha20 genererar en unik 24-bytes nonce för varje
> meddelande — även om jag skickar exakt samma larm två gånger ser
> ciphertexten helt annorlunda ut."

💡 **[Varför]**
> "XChaCha20-Poly1305 är valt framför AES-GCM av en specifik anledning:
> ESP32-C6 saknar AES-hårdvara-acceleration men har snabb 32-bit-aritmetik.
> ChaCha20 är designat för precis den typen av processor.
> Poly1305-MAC ger dessutom autenticitet — fog-sidan vet att meddelandet
> inte manipulerats i transit."

---

### 2b. Negativtest — fel nyckel

🗣️ **[Säg]**
> "Nu visar jag negativtestet. Jag startar fog-servicen temporärt med
> en fel nyckel och skickar ett larm."

⌨️ **[Kör]** — Pi:
```bash
# Stoppa fog-service tillfälligt
# Redigera fog/config/crypto.json, byt ut en byte i nyckeln
# Starta fog-service igen
python src/main.py
```

*Trigga fall*

👁️ **[Visa]** — fog-servicens log:
```
ERROR | DecryptionError: Dekryptering misslyckades
WARNING | Payload kasseras — möjlig manipulation eller fel nyckel
```

🗣️ **[Säg]**
> "Larmet kastas. Det hamnar inte i databasen.
> Det är korrekt beteende — vi vill hellre missa ett larm från en
> okänd källa än att acceptera manipulerad data."

⌨️ **[Kör]** — Återställ rätt nyckel, starta om fog-service.

💡 **[Varför]**
> "Negativtester är lika viktiga som positiva. Om jag bara visar att
> det fungerar när det ska fungera har jag inte testat systemet —
> jag har demonstrerat det. Att nyckelfel ger rätt beteende är
> en del av threat-modellen."

---

### 2c. Nyckelhantering — ingenting hårdkodat

🗣️ **[Säg]**
> "En sista sak om Fas B-1: nyckeln finns aldrig i repot.
> Titta på .gitignore."

⌨️ **[Kör]** — VS Code, öppna `.gitignore`:
```
edge/src/crypto_config.h
fog/config/crypto.json
edge/src/wifi_config.h
edge/src/mqtt_config.h
```

🗣️ **[Säg]**
> "Alla secrets är gitignored. Det är inte säkerhet genom obscurity —
> koden är öppen, algoritmen är dokumenterad. Nyckeln är hemligheten,
> inte designen. Det är Kerckhoffs princip."

---

## SCEN 3 — Fas B-2: Robusthet och NVS-buffer (6 min)

🗣️ **[Säg]**
> "Fas B-1 skyddar data i transit. Men vad händer om nätverket
> kraschar just när en äldre person faller?
>
> Det är det värsta scenariot: ett verkligt larm, ingen broker,
> ingen som märker det. Det är vad Fas B-2 löser."

### 3a. Konceptet — NVS flash-buffer

🗣️ **[Säg]**
> "ESP32-C6 har 8 MB flash. En del av det används som NVS —
> Non-Volatile Storage — ett nyckel-värde-lager som överlever
> omstart och strömavstängning.
>
> Jag har implementerat en cirkulär 16-slots buffer i NVS.
> Varje slot är en blob av fall_event_t — device-ID, tid, severity.
> Om MQTT är nere sparas eventet i NVS istället för att tappas.
> Vid återanslutning töms bufferten automatiskt mot MQTT, i ordning."

👁️ **[Visa]** — VS Code, öppna `edge/src/nvs_buffer.c`:
> Peka på `nvs_buffer_push()` (rad ~80) och `nvs_buffer_pop()` (rad ~115).

🗣️ **[Säg]**
> "Varje push och pop avslutas med `nvs_commit()`.
> Det betyder att även om strömmen försvinner under en skrivning
> är metadata-läget konsistent i flash.
> Det är det embedded-specifika designvalet — vi kan inte ta
> för givet att operationen hinner bli klar."

💡 **[Varför]**
> "NVS-flash-hantering är ett kursmoment i sig — det kräver förståelse
> för hur partitionstabellen är uppbyggd, hur NVS-drivern fungerar, och
> varför `nvs_commit()` är nödvändigt. Det är hårdvara, inte Python."

---

### 3b. Live demo — broker-krasch

🗣️ **[Säg]**
> "Nu kör vi testet live. Jag stänger ner mosquitto på Pi:n,
> triggar ett fall, startar om brokern, och verifierar att larmet
> kommer fram."

⌨️ **[Kör]** — Pi, höger terminal:
```bash
sudo systemctl stop mosquitto
echo "Broker STOPPAD — trigga fall på C6 nu"
```

*Pausa, trigga fall på C6*

👁️ **[Visa]** — Serialmonitor på Windows:
```
W (xxx) PUBLISHER: MQTT ej tillgänglig → larm buffrat i NVS flash (1/16 slots använda). Publiceras vid återanslutning.
```

🗣️ **[Säg]**
> "Larmet är sparat i flash. C6 vet att det väntar.
> Nu startar jag om brokern."

⌨️ **[Kör]** — Pi:
```bash
sudo systemctl start mosquitto
```

👁️ **[Visa]** — Serialmonitor inom ~2 sekunder:
```
I (xxx) MQTT:      Ansluten till broker som 'edge-device'
I (xxx) PUBLISHER: Återsänder NVS-buffrat larm [2026-05-01T10:35:44Z] (0 kvar i buffer)
I (xxx) PUBLISHER: Publicerar: {"device_id":"esp32-c6-...","event":"fall_detected"...}
I (xxx) MQTT:      PUBACK mottagen för msg_id=12
```

👁️ **[Visa]** — Pi, fog-service terminal:
```
INFO | AlarmService | Fall mottaget: device=esp32-c6-XXXXXX ts=2026-05-01T10:35:44Z
INFO | Database     | Sparat larm id=8
```

⌨️ **[Kör]** — Pi:
```bash
sqlite3 fog/database/fallarm.db "SELECT id, device_id, ts FROM alarms ORDER BY id DESC LIMIT 1;"
```

👁️ **[Visa]**
```
8|esp32-c6-XXXXXX|2026-05-01T10:35:44Z
```

🗣️ **[Säg]**
> "Larmet kom fram — 44 sekunder gamla, exakta tidsstämpeln från SNTP,
> trots att nätverket var nere under hela fallhändelsen.
> Det fallet tappades inte."

💡 **[Varför]**
> "Det här är det högsta säkerhetsvärdet i hela projektet.
> Ett fall-larm är inte ett e-postmeddelande — det kan vara
> skillnaden mellan liv och död. Att bevisa att det aldrig
> tappas, med faktisk hårdvara och faktisk broker-krasch,
> är starkare än vilken dokumentation som helst."

---

### 3c. Automatiserat testskript

🗣️ **[Säg]**
> "Det manuella testet är övertygande men inte repeterbart.
> Jag har skrivit ett testskript som kör hela scenariot automatiskt."

👁️ **[Visa]** — VS Code, öppna `fog/scripts/test_b2_robustness.sh`:
> Peka på de fem stegen i koden: subscribe → stop broker → vänta → start broker → verifiera.

🗣️ **[Säg]**
> "Skriptet returnerar exit 0 om larmet kom fram, exit 1 om det
> inte gjorde det. Det kan läggas i CI eller köras inför varje release.
> Det är skillnaden mellan att ha testat systemet och att hoppas att det fungerar."

---

## SCEN 4 — Avslutning: koppling till kursmoment (2 min)

🗣️ **[Säg]**
> "Låt mig knyta ihop vad det här demonstrerar mot kursmomenten:
>
> **Embedded hårdvara:** Jag valde ESP32-C6 aktivt baserat på datablad,
> inte på antaganden. Jag hanterade partitionstabellen manuellt,
> NVS-drivern direkt, och I2C-accelerometern med raw register-reads.
>
> **RTOS-design:** FreeRTOS tasks med väldefinierade ansvarsområden,
> event groups som synkroniseringsprimitiv, och en kö som skiljer
> sensor-logik från nätverks-logik.
>
> **IoT-kommunikation:** MQTT med user/pass-autentisering, QoS 1 för
> garanterad leverans, och ett protokollformat som fog-sidan kan
> validera oberoende av vad edge skickar.
>
> **Säkerhet:** Kryptering som skyddar hälsodata i transit,
> nyckelhantering som inte exponerar secrets i källkod,
> och ett negativtest som verifierar att fel nyckel ger rätt beteende.
>
> **Robusthet:** NVS-buffer som bevisar att ett larm aldrig tappas
> ens under reala felnätscenarios.
>
> Alla dessa delar är implementerade och verifierade på riktig hårdvara —
> inte simulerade."

---

## Beredskap om något kraschar under demot

| Scenario | Åtgärd |
|----------|--------|
| C6 svarar inte på serialmonitor | `Get-Process \| Where ProcessName -like *platformio* \| Stop-Process -Force` → ny monitor |
| WiFi ansluter inte | Kontrollera att Pi/router är igång. Säg: "Anslutningen kräver att Pi är tillgänglig på LAN — det är designat som ett lokalt system." |
| Larm kommer inte fram till DB | Kör `mosquitto_sub -t fallarm/events` manuellt på Pi för att isolera om det är MQTT eller fog-service |
| Fog-service kraschar | `python src/main.py` — den är stateless, startar om rent |
| NVS-buffer flush uteblir | Kontrollera att `pio device monitor` inte har COM-port-konflikt. Eventet finns kvar i flash — det publiceras vid nästa anslutning |
| Broker startar inte om | `sudo systemctl status mosquitto` för att se fel. Vanligaste orsak: conf-syntax-fel. Kör `sudo mosquitto -c /etc/mosquitto/mosquitto.conf` manuellt för att se felet |

---

## Snabbreferens — kommandon

### Windows (edge)
```powershell
# Flash
pio run --target upload

# Monitor
pio device monitor

# Monitor + logga
pio device monitor | Tee-Object -FilePath logs\demo.log

# Filtrera boot-rader
Get-Content logs\demo.log | Select-String "MAIN|WIFI|MQTT|PUBLISHER|NVS"
```

### Raspberry Pi (fog)
```bash
# SSH
ssh pi@192.168.0.67

# Starta fog
cd ~/IoT-Fall_Larm-main/fog
source .venv/bin/activate
python src/main.py

# Kolla databas
sqlite3 database/fallarm.db "SELECT * FROM alarms ORDER BY id DESC LIMIT 5;"

# MQTT sniffer (binärt)
mosquitto_sub -h localhost -p 1883 \
  -u edge-device -P [lösenord] \
  -t "fallarm/events" | xxd | head -10

# Broker av/på
sudo systemctl stop mosquitto
sudo systemctl start mosquitto
sudo systemctl status mosquitto

# B-2 automattest
sudo MQTT_USERNAME=edge-device MQTT_PASSWORD=[lösenord] \
  bash scripts/test_b2_robustness.sh
```
