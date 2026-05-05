# Fas C — Säkerhet i transit: TLS, fail2ban och mTLS

> **Status:** Implementerad 2026-05-03  
> **Föregående fas:** B-3 (SQLCipher, data retention, backup)  
> **Nästa fas:** D (Topic-ACL, revokering, hårdare edge-härdning)

---

## Vad Fas C löser

I Fas A–B skyddades data *i vila* (krypterad databas, krypterade payloads).  
Det saknades fortfarande skydd för data *i rörelse* — trafiken mellan ESP32-C6 och  
Raspberry Pi gick i klartext på det lokala nätverket, och vem som helst på nätverket  
kunde läsa, modifiera eller injicera MQTT-meddelanden.

Fas C adderar tre lager:

| Delleverans | Skyddar mot | Metod |
|-------------|-------------|-------|
| **C-1 TLS** | Avlyssning, MITM-attacker | Krypterat transportlager, server-certifikat |
| **C-2 fail2ban** | Brute-force på inloggning | Automatisk IP-bannning efter upprepade misslyckanden |
| **C-3 mTLS** | Obehöriga enheter, delade lösenord | Per-enhet-certifikat — varje C6 har unik identitet |

---

## C-1 — TLS (Transport Layer Security)

### Vad det gör

Utan TLS är all MQTT-trafik läsbar för vem som helst på nätverket:

```
ESP32 → Pi:  {"device_id":"c6-01","event":"fall_detected",...}  ← synligt
```

Med TLS krypteras hela förbindelsen med AES. Varken innehåll, topic eller credentials  
syns i nätverkstrafiken. Dessutom verifierar ESP32:n att den verkligen pratar med  
*din* Pi och inte en angripare (certifikatverifiering).

**Port:** 1883 (klartext) → 8883 (TLS). Båda kan köra parallellt under migration.

### Nyckelkomponenter

- **`fog/scripts/gen_certs.sh`** — Skapar en intern CA (Certificate Authority) och ett  
  server-certifikat för Mosquitto-brokern. CA:n är "rotförtroendet" — båda sidor  
  litar på den.
- **`fog/config/mosquitto/fallarm-tls.conf`** — Konfigurerar Mosquitto att lyssna på  
  port 8883 med TLS. Pekar på cert-filerna.
- **`edge/src/mqtt.c`** — ESP32 skickar CA-certifikatet till mbedTLS som verifierar  
  broker-certifikatet vid varje anslutning.
- **`edge/src/CMakeLists.txt`** — `EMBED_TXTFILES ca.crt` bäddar in CA-certifikatet direkt  
  i firmware-imagen. Det finns på chippet utan filsystem.

---

## C-2 — fail2ban

### Vad det gör

Även med starka lösenord kan en angripare prova tusentals kombinationer automatiskt  
(brute-force). fail2ban övervakar Mosquittos loggfil och bannr en IP-adress automatiskt  
efter för många misslyckade inloggningsförsök.

```
Angripare försöker lösenord 1, 2, 3, 4, 5...
→ fail2ban ser 5 misslyckanden på 120 sek
→ iptables-regel blockerar IP:n i 10 min
→ Angriparen kan inte ens nå porten
```

**Inställningar (anpassningsbara i `fallarm-jail.conf`):**

| Parameter | Värde | Betydelse |
|-----------|-------|-----------|
| `maxretry` | 5 | Max antal misslyckanden |
| `findtime` | 120 s | Tidsperiod som räknas |
| `bantime` | 600 s | 10 min blockering (höj till 3600 i produktion) |

### Nyckelkomponenter

- **`fog/config/fail2ban/mosquitto.filter`** — Regex-mönster som matchar  
  Mosquittos log-rader för auth-failures.
- **`fog/config/fail2ban/fallarm-jail.conf`** — Definierar reglerna ovan och  
  kopplar filtret till Mosquitto-loggen.

---

## C-3 — mTLS (Mutual TLS, per-enhet-certifikat)

### Vad det gör

I C-1 verifierar klienten (ESP32) att servern (Pi) är äkta. I mTLS verifierar  
*servern också klienten* — varje enhet har ett unikt certifikat signerat av CA:n.

Fördelar jämfört med delade lösenord:

- Om en C6 stjäls eller komprometteras: **revokera bara den enhetens certifikat** —  
  övriga enheter påverkas inte
- Inget lösenord skickas över nätet — certifikatshandskaket bevisar identiteten
- Mosquitto loggar varje enhets CN (t.ex. `esp32-c6-01`) — du ser exakt vilken  
  fysisk enhet som publicerar

```
CA signerar → esp32-c6-01.crt
              esp32-c6-02.crt
              fog-hub.crt

Mosquitto: "Vem är du?" → ESP32 visar esp32-c6-01.crt
           "CA känner igen dig. Välkommen."
```

### Nyckelkomponenter

- **`fog/scripts/gen_device_cert.sh <device_id>`** — Genererar ett klientcertifikat  
  unikt för en enhet, signerat av projektets CA.
- **`fog/config/mosquitto/fallarm-mtls.conf`** — `require_certificate true` —  
  brokern nekar anslutningar utan giltigt klientcertifikat.
- **`edge/src/mqtt.c`** — Kommenterad sektion för `authentication.certificate` +  
  `authentication.key` som aktiveras för C-3.

---

## Testkommandon — steg för steg

Kör alla kommandon från repo-roten på Raspberry Pi:n.

### Steg 1 — Förberedelse

```bash
# Kontrollera att Mosquitto och openssl finns
mosquitto -v 2>&1 | head -1
openssl version

# Installera mosquitto-clients om det saknas
sudo apt install -y mosquitto-clients
```

### Steg 2 — Generera certifikat (C-1)

```bash
bash fog/scripts/gen_certs.sh
# Kontrollera output:
ls -la fog/config/certs/
# Förväntat: ca.key  ca.crt  server.key  server.crt

# Kopiera CA-cert till edge (behövs för firmware-kompilering)
cp fog/config/certs/ca.crt edge/src/ca.crt
```

### Steg 3 — Aktivera TLS på Mosquitto (C-1)

```bash
bash fog/scripts/setup_tls.sh

# Verifiera att port 8883 lyssnar:
ss -tlnp | grep 8883

# Kör testsviten:
bash fog/scripts/test_c1_tls.sh
# Förväntat: 5/5 godkända

# Manuellt TLS-test:
openssl s_client -connect localhost:8883 \
  -CAfile fog/config/certs/ca.crt < /dev/null
# Leta efter: Verify return code: 0 (ok)
```

### Steg 4 — Uppdatera .env och testa fog-hubben

```bash
# Redigera fog/config/.env — avkommentera:
#   MQTT_PORT=8883
#   MQTT_TLS_CAFILE=fog/config/certs/ca.crt

# Starta fog-hubben och verifiera att den ansluter via TLS:
cd fog && python -m src.main
# Förväntat i logg: "TLS aktiverad (CA=fog/config/certs/ca.crt)"

# Testa simulatorn med TLS:
python fog/scripts/edge_simulator.py \
  --port 8883 \
  --tls-cafile fog/config/certs/ca.crt \
  --username edge-device \
  --password sensor-fallarm-2026
```

### Steg 5 — Aktivera fail2ban (C-2)

```bash
bash fog/scripts/setup_fail2ban.sh

# Verifiera att jail är aktiv:
sudo fail2ban-client status mosquitto-auth

# Kör testsviten (OBS: triggar faktisk bannning av localhost):
bash fog/scripts/test_c2_fail2ban.sh
# Förväntat: 4/4 godkända

# Se live-logg för bannningar:
sudo journalctl -u fail2ban -f
```

### Steg 6 — Generera per-enhet-certifikat (C-3)

```bash
# Fog-hubben
bash fog/scripts/gen_device_cert.sh fog-hub

# ESP32-C6 (upprepa för varje fysisk enhet)
bash fog/scripts/gen_device_cert.sh esp32-c6-01

# Verifiera:
ls fog/config/certs/devices/
# Förväntat: fog-hub/  esp32-c6-01/
```

### Steg 7 — Aktivera mTLS (C-3)

```bash
bash fog/scripts/setup_mtls.sh

# Kör testsviten:
bash fog/scripts/test_c3_mtls.sh
# Förväntat: 4/4 godkända

# Manuellt test — anslut med klientcertifikat:
mosquitto_pub \
  --cafile fog/config/certs/ca.crt \
  --cert fog/config/certs/devices/esp32-c6-01/client.crt \
  --key fog/config/certs/devices/esp32-c6-01/client.key \
  -h localhost -p 8883 \
  -t fallarm/test -m "mtls-test"

# Manuellt test — anslut UTAN certifikat (ska misslyckas):
mosquitto_pub \
  --cafile fog/config/certs/ca.crt \
  -h localhost -p 8883 \
  -t fallarm/test -m "ska-avvisas"
# Förväntat: Connection error / SSL error
```

### Steg 8 — Edge-firmware med mTLS

```bash
# Kopiera klientcertifikat till edge/src/
cp fog/config/certs/devices/esp32-c6-01/client.crt edge/src/client.crt
cp fog/config/certs/devices/esp32-c6-01/client.key edge/src/client.key

# Avkommentera EMBED_FILES och mTLS-koden i:
#   edge/src/CMakeLists.txt  (client.crt, client.key)
#   edge/src/mqtt_config.h   (extern deklarationer)
#   edge/src/mqtt.c          (credentials.authentication.certificate/key)

# Bygg och flasha:
cd edge && pio run --target upload
```

---

## Viktigt att tänka på för Fas C

### Certifikatens livslängd

Server-cert och enhetscert gäller i ~2 år (825 dagar). Sätt en påminnelse i kalendern  
att förnya dem. `gen_certs.sh` och `gen_device_cert.sh` behöver köras om, och  
firmware behöver reflashas med nytt `ca.crt`.

### Privata nycklar är HEMLIGA

`ca.key` och alla `client.key`-filer ska aldrig lämna Pi:n (eller edge-chippet).  
De är gitignorerade. Om `ca.key` läcker kan angriparen skapa certifikat som  
brokern litar på — rotera hela CA:n i så fall.

### Backup av CA-nyckeln

Om `ca.key` förloras kan inga nya enhetscertifikat skapas och inga certifikat  
förnyas. Spara en krypterad kopia på en säker plats (t.ex. USB i ett kassaskåp).

### fail2ban och localhost

`ignoreip = 127.0.0.1/8` i jail-konfigurationen skyddar mot att fog-hubben  
(som ansluter lokalt) råkar banna sig själv. Ändra inte det utan att veta vad  
du gör — en utlåst fog-hub kan inte ta emot larm.

### Övergångsperiod — port 1883

Under migrering är port 1883 (klartext) fortfarande öppen parallellt med 8883.  
När alla klienter (edge + simulator) verifierats på 8883, stäng 1883 i  
`fallarm-tls.conf` (eller `fallarm-mtls.conf`).

### mTLS ersätter lösenord — .env behöver uppdateras

I mTLS-läge autentiserar certifikatet — MQTT-lösenordet behövs inte längre.  
Uppdatera `.env`:
```
# Ta bort eller lämna tomma:
# MQTT_USERNAME=
# MQTT_PASSWORD=

# Aktivera mTLS:
MQTT_TLS_CAFILE=fog/config/certs/ca.crt
MQTT_TLS_CERTFILE=fog/config/certs/devices/fog-hub/client.crt
MQTT_TLS_KEYFILE=fog/config/certs/devices/fog-hub/client.key
```

---

## Nästa fas — Fas D

Fas C stänger de stora hålen i transportlagret. Vad som återstår:

### D-1 — Topic-ACL (fine-grained behörigheter)

Just nu kan `edge-device` tekniskt sett prenumerera på `fallarm/events` och läsa  
andras larm. Med ACL-filen begränsas varje identitet till exakt rätt rättighet:

```
# /etc/mosquitto/fallarm-acl.conf
user esp32-c6-01
topic write fallarm/events      # får bara publicera, inte läsa

user fog-hub
topic read fallarm/events       # får bara läsa, inte publicera
```

Aktiveras med `acl_file` i `fallarm-mtls.conf`. En rad i Mosquitto-konfigurationen.

### D-2 — Certifikatrevokering (CRL)

Om en enhet komprometteras behöver dess certifikat blockeras omedelbart utan att  
vänta på att det löper ut. Lösningen är en CRL (Certificate Revocation List) —  
Mosquitto kontrollerar listan vid varje anslutning.

```bash
# Revokera esp32-c6-01 (komprometterad enhet):
openssl ca -revoke fog/config/certs/devices/esp32-c6-01/client.crt \
  -keyfile fog/config/certs/ca.key \
  -cert fog/config/certs/ca.crt
# Uppdatera CRL → Mosquitto nekar den enheten direkt
```

### D-3 — Rate-limiting per klient

Skyddar mot att en enhet (eller angripare som har ett giltigt certifikat) floodar  
brokern med tusentals meddelanden. Kan implementeras med Mosquitto-plugin eller  
en gateway-proxy (t.ex. EMQX).

### D-4 — Payload-signering (HMAC)

Libsodium-krypteringen (Fas B-1) skyddar mot avlyssning. HMAC adderar  
*integritetsskydd* — mottagaren kan bevisa att payloaden inte modifierades i  
transit, inte ens av en komprometterad broker.

---

## Säkerhetsöversikt efter Fas C

| Hot | Skydd |
|-----|-------|
| Avlyssning på nätverket | TLS krypterar all trafik (C-1) |
| MITM-attack (fejkad broker) | Certifikatverifiering mot CA (C-1) |
| Brute-force på inloggning | fail2ban bannr IP:n (C-2) |
| Obehörig enhet ansluter | mTLS kräver CA-signerat certifikat (C-3) |
| Komprometterad enhet | Revokera enhetens cert (D-2, nästa fas) |
| Payload avlyssning | XChaCha20 secretbox (Fas B-1, kvar) |
| Data läcka vid disktjuv | SQLCipher AES-256 (Fas B-3, kvar) |
| Data kvar för länge | Retention 90 dagar (Fas B-3, kvar) |
