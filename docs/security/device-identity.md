# Device Identity — två implementationer för två chip

## Bakgrund

IoT Fall-Larm-teamet använder två olika ESP32-varianter med olika hårdvarufunktioner.
Det har lett till två parallella implementationer av device identity, båda korrekta
för sitt respektive chip.

| | ESP32-C6 | ESP32-H2 |
|---|---|---|
| Primär radio | WiFi + BLE + 802.15.4 | Zigbee / Thread / BLE (ingen WiFi) |
| Ansvarig | Pat | Mahdi |
| Identity-modul | `device_id.c` | `security.c` |
| ID-format | `esp32-c6-aabbcc` | `DEV-A3F7C21B` |

---

## Alternativ 1 — MAC-baserat ID (`device_id.c`, ESP32-C6)

### Hur det fungerar

Läser enhetens WiFi-MAC-adress via `esp_read_mac()` och bygger ett ID av de tre
sista byten. Resultatet cachas i minnet — inga skrivningar till flash behövs.

```c
// Exempel på genererat ID
"esp32-c6-a4b3c2"
```

### Egenskaper

- ID är **fabriksunikt garanterat** (IEEE 802 MAC-adress)
- Kräver ingen NVS-lagring
- Kräver att chipet har WiFi (fungerar inte på H2)
- Enkel och snabb — ingen risk för kollision

### Begränsning

`esp_read_mac(mac, ESP_MAC_WIFI_STA)` returnerar fel på chip utan WiFi-stack.
Därför kan inte denna modul användas på ESP32-H2.

---

## Alternativ 2 — NVS-baserat ID + hemlig nyckel (`security.c`, ESP32-H2)

### Hur det fungerar

Genererar ett slumpmässigt ID och en 32-byte hemlig nyckel via `esp_random()`
(hårdvaru-RNG) vid första uppstarten och sparar dem i NVS (non-volatile storage).
Vid alla efterföljande uppstarter laddas värdena från flash.

```c
// Exempel på genererat ID (första boot)
"DEV-A3F7C21B"

// Samma ID laddas vid omstart
"DEV-A3F7C21B"
```

### Egenskaper

- Fungerar på **alla ESP32-varianter** oavsett radiostack
- ID och nyckel överlever omstarter (NVS-persistent)
- Tillför en **32-byte hemlig nyckel** — möjliggör framtida autentisering mot fog
- Något mer komplex (NVS-hantering, risk för flash-slitage vid många raderingar)

### Serial monitor-output

Första boot:
```
I (312) SECURITY: Device ID genererat: DEV-A3F7C21B
I (318) SECURITY: Hemlig nyckel genererad.
```

Omstart utan flash:
```
I (312) SECURITY: Device ID laddat: DEV-A3F7C21B
I (318) SECURITY: Hemlig nyckel laddad.
```

---

## Jämförelse

| Egenskap | `device_id.c` (C6) | `security.c` (H2) |
|---|---|---|
| ID-källa | WiFi MAC (fabrik) | esp_random() (NVS-sparat) |
| Unikhet | Garanterad | Extremt hög (32-bit random) |
| Chip-krav | Kräver WiFi | Chip-oberoende |
| NVS-lagring | Nej | Ja |
| Hemlig nyckel | Ja (32 bytes, NVS) | Ja (32 bytes, NVS) |
| Integrerat i main.c | Ja | Ja (via device_id_init) |

---

## Framtida riktning

Den hemliga nyckeln i `security.c` är tänkt som grund för enklare
enhetsautentisering mot fog-hubben — ett alternativ till mTLS för enklare
driftsättning. Ingenting är ändrat i befintlig kod; det är ett designförslag
för nästa fas.

Möjliga nästa steg:
- Använda `security_get_key()` för HMAC-signering av MQTT-payload
- Kombinera MAC-ID (C6) med NVS-nyckel för starkare identitet
- Gemensam abstraktion som fungerar på båda chip via `#ifdef CONFIG_SOC_WIFI_SUPPORTED`
