# Live-verifiering 2026-05-03 - ESP32-C6 till fog-hubb

## Syfte

Syftet med testpasset var att verifiera att Fall-Larm fungerar hela vägen från fysisk ESP32-C6 till Raspberry Pi fog-hubb och databas. Fokus låg på tre saker:

- Fall-detektering på riktig hårdvara.
- Robusthet när MQTT/TLS inte är tillgängligt.
- End-to-end-flöde när TLS och broker fungerar.

## Vad som först inte fungerade

Vid första testet fungerade edge-delen, men MQTT/TLS misslyckades.

ESP32-C6 visade:

```text
Connection reset by peer
TCP/TLS-fel
Frånkopplad från broker - esp-mqtt återansluter
```

Orsaken var att Mosquitto på Raspberry Pi bara lyssnade på port 1883. ESP32-C6 försökte däremot ansluta till TLS-porten 8883:

```text
MQTT-klient startad mot mqtts://192.168.0.67:8883
```

Fog-hubben hade också ett separat databasproblem:

```text
sqlite3.DatabaseError: file is not a database
```

Den gamla databasen gick inte att läsa i det aktuella läget. För att komma vidare i demot flyttades den gamla DB-filen undan och systemet fick skapa en ny testdatabas.

## Åtgärder som gjordes

1. `nvs_buffer.c` lades till i edge-bygget.

   `publisher.c` använde NVS-buffer, men `nvs_buffer.c` saknades i `edge/src/CMakeLists.txt`. Det gjorde att firmware-risk fanns vid länkning. Efter fixen bygger edge-firmware korrekt.

2. TLS-certifikat skapades på Raspberry Pi.

   `fog/scripts/gen_certs.sh` kördes och skapade CA-certifikat och servercertifikat till Mosquitto.

3. Mosquitto TLS-konfiguration aktiverades.

   `fog/scripts/setup_tls.sh` kopierade certifikat och installerade TLS-config. Mosquitto startade först inte, eftersom `password_file` fanns definierad två gånger. Felet var:

   ```text
   Error: Duplicate password_file value in configuration.
   ```

   Lösningen var att kommentera bort den extra `password_file`-raden i `/etc/mosquitto/conf.d/fallarm-tls.conf`.

4. Mosquitto verifierades på båda portar.

   Efter omstart visade Pi:

   ```text
   0.0.0.0:1883
   0.0.0.0:8883
   [::]:8883
   ```

   Det betyder att både okrypterad MQTT och MQTT över TLS var aktiva.

5. Pi:ns `ca.crt` kopierades till edge.

   CA-certifikatet från Raspberry Pi kopierades till:

   ```text
   edge/src/ca.crt
   ```

6. Certifikatinbäddning ändrades från `EMBED_FILES` till `EMBED_TXTFILES`.

   ESP32-C6 gav först:

   ```text
   ESP_ERR_MBEDTLS_X509_CRT_PARSE_FAILED
   ```

   Orsaken var att PEM-certifikatet bäddades in som binär fil. PEM-certifikat ska bäddas in som text så mbedTLS kan parsa dem korrekt. Därför ändrades `edge/src/CMakeLists.txt` till `EMBED_TXTFILES`.

## Verifierat resultat

Efter fixarna visade ESP32-C6:

```text
WIFI: Ansluten - IP: 192.168.0.71
MQTT: MQTT-klient startad mot mqtts://192.168.0.67:8883 (TLS), topic 'fallarm/events'
TIMESYNC: Tid synkad
MQTT: Ansluten till broker via TLS som 'edge-device'
```

Det verifierar att:

- ESP32-C6 ansluter till WiFi.
- SNTP/tidssynkning fungerar.
- ESP32-C6 når Raspberry Pi på port 8883.
- TLS-certifikatet accepteras.
- MQTT-autentisering fungerar med användaren `edge-device`.

Vid falltest visade edge:

```text
Fas 1: fritt fall detekterat!
Fas 2: impact detekterat!
Fall bekräftat!
LARM! Fall detekterat!
Fall-event köat för publicering
```

När MQTT/TLS tidigare låg nere buffrades larmet lokalt:

```text
NVS_BUFFER: Push -> slot s01 | buffert: 2/16
MQTT ej tillgänglig -> larm buffrat i NVS flash
```

När TLS fungerade igen tog fog-hubben emot larmen:

```text
Meddelande mottaget på fallarm/events
Larm sparat i databas
FALL-LARM från esp32-c6-86992c
```

Databaskontrollen visade flera sparade larm:

```text
esp32-c6-86992c  fall_detected  high
```

## Slutsats

Testpasset verifierade ett komplett end-to-end-flöde:

```text
ESP32-C6 -> WiFi -> MQTT över TLS -> Mosquitto -> fog-service -> databas
```

Det verifierade också robusthet: larm tappades inte när MQTT/TLS låg nere, utan sparades i NVS-flash och kunde skickas vidare när anslutningen fungerade igen.

## Kvar att förbättra

- Fog-hubben ansluter fortfarande lokalt till Mosquitto på `127.0.0.1:1883`. Det är okej för demo eftersom broker och fog-service kör på samma Pi, men för hårdare säkerhetsläge kan även fog-klienten konfigureras att använda TLS.
- Databasen kördes som ny testdatabas. SQLCipher bör installeras/verifieras om databaskryptering ska visas som färdig i slutredovisningen.
- mTLS är förberett i scripts och dokumentation men inte aktiverat på ESP32-C6.
- Puls, SpO2 och temperatur skickas som `null`, eftersom dessa sensorer inte är implementerade i v1.

## Kort presentationsformulering

"Här visar jag hela kedjan från fysisk ESP32-C6 till Raspberry Pi och databas. ESP32-C6 detekterar ett fall, bygger ett larm med device-id och tidsstämpel och skickar det via MQTT över TLS till brokern. Fog-hubben tar emot meddelandet, dekrypterar payloaden och sparar larmet i databasen. När MQTT låg nere sparades larmet i NVS-buffer, vilket visar att systemet inte tappar kritiska larm vid tillfälligt nätverksfel."
