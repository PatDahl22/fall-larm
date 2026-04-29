# Skriftlig inlämning — Problem och lösningar

Det här dokumentet är skrivet i den struktur som anges i kursens
**Skriftlig inlämning**-mall. För varje problem dokumenteras:

- **Problemet** (vad gick fel)
- **Hur jag upptäckte det** (vilket symptom såg jag)
- **Orsak** (root cause efter analys)
- **Lösning** (vad jag gjorde åt det)
- **Vad jag lärde mig** (kunskap att ta med vidare)

Problemen är ordnade kronologiskt, från projektets start till Fas A:s
slut.

---

## P1 — Felval av mikrokontroller (ESP32-H2)

**Problemet:** Den ESP32-H2 jag valde för edge-enheten (armbandet) kunde
inte ansluta till WiFi, vilket är förutsättningen för MQTT-kommunikation
mot fog-hubben.

**Hur jag upptäckte det:** När jag började implementera nätverksstacken
i firmware:n hittade jag inga `esp_wifi`-symboler i ESP-IDF-byggsystemet
för H2. Granskning av ESP32-H2-databladet på espressif.com visade att
chippet stödjer **bara** 802.15.4 (Thread/Zigbee) och Bluetooth Low Energy
— ingen WiFi-radio.

**Orsak:** Vid komponentvalet utgick jag från att alla ESP32-varianter
har WiFi (vilket gäller ursprungs-ESP32, ESP32-S2, ESP32-S3, ESP32-C3 och
ESP32-C6). H2 är dock specialiserad för mesh-nätverk och har inte WiFi.
Variantbokstaven betyder mer än jag trott.

**Lösning:** Beställde ESP32-C6-WROOM-1 (DevKitC-1). C6 stödjer 2.4 GHz
WiFi 6, BT 5 och 802.15.4 på samma chip — en superset av både ursprungs-
ESP32 (WiFi+BT) och H2 (802.15.4). Edge-koden i C-modulerna kunde porteras
oförändrad; bara nya WiFi/MQTT-moduler lades till.

**Vad jag lärde mig:** Kontrollera **datablad** för specifika
connectivity-features (WiFi-band, Bluetooth-version, 802.15.4) **innan**
beställning. Jämför också mot projektets faktiska kommunikations-
arkitektur. Att H2 är optimerad för låg energi i mesh-nätverk är inte
fel — det är fel kontext för **mitt** system.

---

## P2 — Demo-startläge: simulatorfiler nådde aldrig Pi:n

**Problemet:** Inför skoldemot 2026-04-24 hade jag pushat
`edge_simulator.py` och relaterade filer från Windows till GitHub, men
filerna fanns inte på Pi:n när jag försökte köra demot. SSH-list visade
bara gamla filer.

**Hur jag upptäckte det:** Kvällen före demot körde jag testplanen och
upptäckte att `bash scripts/run_simulator.sh` på Pi:n misslyckades med
"file not found" på filer som jag visste fanns på Windows och var pushade.

**Orsak:** `git pull` på Pi:n hade aborterat med felmeddelandet *"Your
local changes to the following files would be overwritten by merge:
fog/scripts/run_simulator.sh"*. Pi:n hade en lokal experimentell version
av filen, och Git skyddade den från överskrivning. Pulle aborterade tyst,
och jag noterade aldrig felmeddelandet — antog bara att pullen hade gått
igenom.

**Lösning:** På Pi:n:

```bash
git stash push -m "local run_simulator changes"
git pull
```

Stash:en parkerade de lokala ändringarna säkert (kunde återställas om
behövda) och pullen gick sedan rent.

**Vad jag lärde mig:** Verifiera alltid att `git pull` faktiskt
applicerade commits genom att kolla `git log --oneline -5` efteråt. När
två maskiner (Windows + Pi) ska synkas är det inte säkert att en
"Already up to date"-blick räcker. Gör en nyckelfil-check:
`ls -la kritisk-fil` efter pull.

---

## P3 — Mosquitto-passwd ägs inte av root

**Problemet:** Vid aktivering av MQTT-autentisering under skoldemot
visade mosquittos systemd-logg en varning: *"File
/etc/mosquitto/fallarm_passwd owner is not root. Future versions will
refuse to load this file."*

**Hur jag upptäckte det:** Output från `setup_mqtt_auth.sh` visade
varningen tre gånger när scriptet verifierade brokerkonfigurationen.

**Orsak:** `mosquitto_passwd`-kommandot skapade filen under min
inloggade användare. Mosquitto-tjänsten körs som användaren `mosquitto`,
men best practice (och framtida krav i mosquitto 3.x) är att passwd-filen
ägs av `root` med `mosquitto`-gruppen som läs-only. Min variant gav
för bred behörighet.

**Lösning:** Eftersom det var ett demo med medvetet öppna lösenord lät
jag det stå men dokumenterade det som "städa innan produktion". I
produktionsdeployment skulle fixen vara:

```bash
sudo chown root:mosquitto /etc/mosquitto/fallarm_passwd
sudo chmod 0640 /etc/mosquitto/fallarm_passwd
```

**Vad jag lärde mig:** Säkerhetsverktyg ger framåt-kompatibilitets-
varningar för att tvinga riktiga vanor. Att ignorera "future versions"-
varningar är skuldsättning som senare blir akut. Skriv ner alla
varningar i en städlista direkt så de inte glöms bort.

---

## P4 — Edge-kod splittrad i två repon

**Problemet:** När jag skulle börja Fas A (riktig hårdvara mot fog) låg
edge-koden i `IoT-Fall_Larm/edge/` (ESP32-H2-firmware) medan
fog-säkerhetsarbetet från demot låg i `IoT-Fall_Larm-main/fog/`. Två
parallella repon med olika delar av samma projekt.

**Hur jag upptäckte det:** Vid första `Glob`-sökningen efter edge-kod i
det aktiva repot hittades inga `.c`-filer. En sökning i den andra
repo-mappen visade däremot komplett firmware-kod.

**Orsak:** Två separata git-clone'ar i två olika mappar. När jag växlade
fokus mellan edge och fog gjorde jag det genom att byta mapp istället
för att synka ändringar mellan dem. Båda repona pekade mot samma GitHub-
remote, men hade utvecklats på olika branches utan koordinering.

**Lösning:** Konsoliderade till `IoT-Fall_Larm-main`. Kopierade alla
edge-filer (`accelerometer.c/h`, `button.c/h`, `buzzer.c/h`, `led.c/h`,
`main.c/h`) från det gamla repot. La till nya moduler för WiFi, MQTT,
publisher direkt i samma struktur. Det gamla repot lämnas som arkiv.

**Vad jag lärde mig:** Två git-checkouts av samma projekt på samma
maskin är farligt. Parallell utveckling fungerar bara med tydliga
branches och regelbunden synkning. Nästa gång: använd `git worktree`
om jag vill ha flera arbetsmappar mot samma repo.

---

## P5 — Boot-loop på ESP32-C6: firmware för stor för partition

**Problemet:** Efter första lyckade upload till C6 hamnade chippet i en
oändlig boot-loop. Inget av min applikationskod kördes.

**Hur jag upptäckte det:** Seriell monitor visade upprepade gånger:

E (286) esp_image: Image length 1071536 doesn't fit in partition length 1048576
E (287) boot: Factory app partition is not bootable
E (290) boot: No bootable app partitions in the partition table
ESP-ROM:esp32c6-20220919
[reset, boot, repeat]

**Orsak:** ESP-IDF:s default-partition `SINGLE_APP` reserverar 1 MB
(0x100000 = 1 048 576 bytes) för applikationen. Min firmware var
1 071 536 bytes — ~22 KB för stor. Storleken kommer från att jag länkar
in hela ESP-IDF-stacken: WiFi (~300 KB), lwIP (~150 KB), mbedTLS
(~200 KB), esp-mqtt (~80 KB), FreeRTOS-kärnan (~100 KB) plus min
applikationskod (~50 KB).

**Lösning:** Två misslyckade försök innan slutgiltig fix:

*Försök 1 (misslyckades)*: Ändrade `sdkconfig.defaults` till
`CONFIG_PARTITION_TABLE_SINGLE_APP_LARGE=y`. Den cachade filen
`sdkconfig.esp32-c6-devkitc-1` plockade inte upp ändringen.

*Försök 2 (misslyckades)*: Raderade cachat sdkconfig så det
regenererades. Sdkconfig fick rätt värde, men ninja-byggsystemet ansåg
att `.pio/build/.../partition-table.bin` var up-to-date och regenererade
inte den. Gamla 1 MB-partitionen flashades fortfarande.

*Försök 3 (lyckades)*: Bypassa sdkconfig helt med en custom
`partitions.csv`:

```csv
# Name,     Type, SubType,  Offset,   Size,     Flags
nvs,        data, nvs,      0x9000,   0x6000,
phy_init,   data, phy,      0xf000,   0x1000,
factory,    app,  factory,  0x10000,  0x200000,
```

Plus i `platformio.ini`:

```ini
board_build.partitions  = partitions.csv
board_build.flash_size  = 8MB
```

Plus full clean och nybygge:

```powershell
Remove-Item -Force sdkconfig.esp32-c6-devkitc-1
Remove-Item -Recurse -Force .pio
pio run --target erase
pio run --target upload
```

**Vad jag lärde mig:** ESP-IDF:s build-system har **flera** lager av
cache (sdkconfig, ninja, .pio-mappen, chippets flash). När en
config-ändring inte slår igenom är det nästan alltid cache som ljuger.
För critical config som partition-tabell: ange explicit i
`platformio.ini` så det blir entydigt och **bypassa** sdkconfig.

---

## P6 — Mosquitto bara på localhost: C6 kunde inte nå brokern

**Problemet:** När boot-loopen var löst anslöt C6:n till WiFi och fick
korrekt tid via SNTP, men MQTT-anslutningen failade direkt vid TCP-
nivån.

**Hur jag upptäckte det:** Loggen visade:

E esp-tls: [sock=54] delayed connect error: Connection reset by peer
E transport_base: Failed to open a new connection: 32772
W MQTT: Frånkopplad från broker — esp-mqtt återansluter

Från Windows verifierade jag med `Test-NetConnection`:

PingSucceeded:    True   ← Pi nås
TcpTestSucceeded: False  ← men port 1883 vägrar

**Orsak:** Mosquitto 2.0+ är secure-by-default — binder sig bara till
`127.0.0.1` (localhost), inte alla interfaces. På Pi:n bekräftat med:
LISTEN  127.0.0.1:1883
LISTEN  [::1]:1883

Detta fungerade under skoldemot eftersom simulatorn körde **på Pi:n**
och använde loopback. C6:n från LAN nådde aldrig brokern.

**Lösning:** Öppnade lyssnaren på alla interfaces. Skapade
`/etc/mosquitto/conf.d/fallarm-listener.conf`:

listener 1883 0.0.0.0
allow_anonymous false
password_file /etc/mosquitto/fallarm_passwd

Tog bort gamla `fallarm-auth.conf` (innehållet konsoliderat). Restart
mosquitto. Verifiering:
LISTEN  0.0.0.0:1883   ← lyssnar nu på alla IPv4-interfaces

**Vad jag lärde mig:** Defaults skyddar mot misstag, men de kan också
**dölja** funktionalitet. Mosquittos säkrare default är bra för många
scenarier men ett tyst hinder för LAN-baserade IoT-arkitekturer. När
en service "fungerade förut" och plötsligt inte gör det — kontrollera
binding och lyssnar-config först. `ss -tlnp` är en bästa-vän-kommando.

---

## P7 — COM-port-konflikt: två portar för en C6

**Problemet:** Den första `pio run --target upload` failade med
*"Could not open COM8, the port is busy or doesn't exist"*. Senare,
även när C6 var inkopplad, dök det upp **två** olika COM-portar i
Enhetshanteraren.

**Hur jag upptäckte det:** Enhetshanteraren visade:

- COM9 — "Seriell USB-enhet"
- COM10 — "USB-Enhanced-SERIAL CH343"

**Orsak:** ESP32-C6-DevKitC-1-kortet har **två** seriella interfaces
mot USB:

1. C6:s inbyggda USB-Serial-JTAG (native USB-CDC) → COM9
2. En CH343 UART-bryggchip på dev-kortet → COM10

Båda är simultant aktiva. `esptool.py` (som PlatformIO använder för
upload) förväntar sig UART-bryggan, inte den native USB-JTAG. Min
`platformio.ini` hade `upload_port = COM8` ärvd från ESP32-H2-eran,
vilket inte ens existerade.

**Lösning:** Uppdaterade `platformio.ini`:

```ini
upload_port  = COM10
monitor_port = COM10

```

**Vad jag lärde mig:** Modern ESP32-utvecklingskort exponerar ofta
flera serial-interfaces för olika syften (debugging via JTAG, vanlig
UART, native USB-CDC). När du flashar med klassisk esptool — använd
**UART-bryggans** port. Native USB är för JTAG-debugging eller native
USB-CDC-applikationer.

---

## P8 — Monitor scrollade för fort att läsa boot-output

**Problemet:** Vid serial monitor-sessions försvann boot-rader (MAIN,
WIFI, MQTT-anslutning) ovanför skärmen inom någon sekund. Bara
accelerometer-rader var synliga.

**Hur jag upptäckte det:** Försökte verifiera att WiFi anslöt och
MQTT-broker nåddes — men kunde aldrig fånga raderna live.

**Orsak:** `accelerometer_task` loggade X/Y/Z var 150:e ms = ~6 rader/s.
Boot-output (~30 rader totalt på <5 sekunder) blev översköljt.
Terminal-bufferns scrollback var för kort för att rulla tillbaka.

**Lösning:** Två komplementära fixar:

*1. Glesa loggning utan att ändra sensor-sampling.* I `accelerometer.c`:

```c
static int log_counter = 0;
const int LOG_EVERY_N_SAMPLES = 33;  /* 33 * 150ms ≈ 5s */

if (++log_counter >= LOG_EVERY_N_SAMPLES) {
    ESP_LOGI(TAG, "X:%.2f Y:%.2f Z:%.2f Total:%.2f", ...);
    log_counter = 0;
}
```

Fall-detektering kvarstår på 150ms granularitet.

*2. Spara monitor till fil.*

```powershell
pio device monitor | Tee-Object -FilePath logs\boot.log
Get-Content logs\boot.log | Select-String "MAIN|WIFI|MQTT|BOOTSTRAP"
```

**Vad jag lärde mig:** Loggning är inte gratis. För hög rate gör loggar
oanvändbara — bättre med information var 5:e sekund som **syns** än
var 150:e ms som **drunknar**. Skilj på sensor-samplingsfrekvens
(diktat av algoritmkrav) och loggfrekvens (diktat av människans
läshastighet).

---

## P9 — Multipla Monitor-instanser krockar om COM-port

**Problemet:** Efter ett par fram-och-tillbaka mellan monitor och
PowerShell-prompten började nya `pio device monitor`-anrop misslyckas
med *"Disconnected (PermissionError(13, 'Åtkomst nekad.'))"* följt av
oförutsägbar dans mellan "Reconnecting" och "Connected".

**Hur jag upptäckte det:** Monitor-output från senaste sessionen var
helt tom medan tidigare sessioner hade fungerat.

**Orsak:** PlatformIO Monitor är en separat Python-process. När jag
stängde terminalfönster utan att avsluta monitor med `Ctrl+C` lämnade
processen kvar — och höll COM-porten öppen. Nästa Monitor-instans
försökte öppna en redan upptagen port och fick PermissionError.

**Lösning:**

```powershell
Get-Process | Where-Object {
  $_.ProcessName -like "*platformio*"
} | Stop-Process -Force
```

Plus alltid avsluta monitor med `Ctrl+C` innan nya kommandon.

**Vad jag lärde mig:** Serial-portar är **exklusiva resurser** — bara
en process kan hålla dem åt gången. Operativsystemet städar inte alltid
upp efter sig när processer dör onormalt. Ha en `Stop-Process`-snippet
redo i utvecklingsmiljön.

---

## P10 — PlatformIO CLI inte tillgänglig i PowerShell

**Problemet:** Jag ville växla från VS Code-extension-knappar till
PowerShell-CLI för bättre kontroll och felmeddelanden, men `pio
--version` svarade "command not recognized".

**Hur jag upptäckte det:** Försökte köra `pio run` direkt från
terminalen och fick `CommandNotFoundException`.

**Orsak:** Pioarduino-extensionen (PlatformIO-fork som jag använder
för C6-stöd) installerar PlatformIO i sin egen virtuella miljö under
`C:\Users\nail-\.platformio\penv\Scripts\`. Den miljön är inte på
system-PATH som default — bara extensionen själv vet om den.

**Lösning:** La till penv:s Scripts-mapp till User-PATH:

```powershell
$pioPath = "$env:USERPROFILE\.platformio\penv\Scripts"
[Environment]::SetEnvironmentVariable(
  "PATH",
  "$([Environment]::GetEnvironmentVariable('PATH', 'User'));$pioPath",
  "User"
)
```

Stängde och öppnade ny PowerShell — `pio --version` fungerade.

**Vad jag lärde mig:** GUI-verktyg som "bara fungerar" har ofta
backenden gömd i sandlådor. När jag vill mer kontroll behöver jag
exponera den. PATH-modifikationer ska göras på User-nivå (inte System)
för säkerhet, och det krävs alltid en ny terminal för att ändringen
ska gälla.

---

## Sammanfattning: vad de tio problemen har gemensamt

Tre teman återkommer:

1. **Defaults är inte alltid rätt för min kontext.** ESP32-H2:s mesh-
   profil, mosquittos localhost-binding, ESP-IDF:s 1 MB-partition,
   PlatformIO:s sandlådade penv — alla är "säkra defaults" som inte
   matchade mitt scenario. Lärdom: **läs defaults aktivt** och ifrågasätt
   dem mot mina egna krav.

2. **Cache är min favorit-fiende när config inte tar.** Sdkconfig,
   ninja, .pio, chippets flash, COM-portars OS-handles — varje gång
   en ändring "inte applicerades" var det cache. Lärdom: **misstänk
   cache först**, verifiera explicit.

3. **Bra felmeddelanden hade halverat felsökningstiden.** Mosquittos
   "Connection reset by peer" säger inte "jag lyssnar bara på localhost";
   esptools "Could not open COM8" säger inte "porten finns inte".
   Lärdom: **bygg bra felmeddelanden i mitt eget system** så framtida
   debug blir snabbare.

---

## Hur dessa problem mappar till kursens mål

Problemen ovan demonstrerar förmåga inom:

- **Mål 1 (programmera inbyggda system):** P5, P7, P8, P10 — direkt
  arbete med ESP-IDF, FreeRTOS, partition-layout, USB-serial.
- **Mål 2 (säkerhet):** P3, P6 — autentisering, lyssnar-binding,
  förståelse för secure-by-default.
- **Mål 3 (testning):** P1, P5 — verifiering av antaganden mot datablad
  och faktisk hårdvara, iterativa testförsök.
- **Mål 4 (hårdvara):** P1, P5, P7 — datablad, partition-storlekar,
  dev-board-arkitektur.
- **Mål 5 (verktyg):** P9, P10 — PlatformIO, esptool, mosquitto,
  ss/lsof, PowerShell-skripting.
- **Mål 6 (tillämpa):** Hela projektet — implementation från noll till
  fungerande end-to-end-system.
- **Mål 7 (självständig reflektion):** Detta dokument — kritisk analys
  av varje problem med "vad jag lärde mig".
