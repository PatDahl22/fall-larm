# MQTT Security

## Nuläge
MQTT används mellan edge och fog. Brokern (Mosquitto) kör på fog-hubben
och lyssnar på port 1883 inom det lokala nätverket.

Projektet stödjer två driftlägen:

- **Anonymt läge** (standard, demo-baseline) — vem som helst på nätverket
  kan publicera och prenumerera. Används som utgångsläge för att visa
  attackytan.
- **Autentiserat läge** — klienter måste presentera giltiga credentials
  för att få publicera eller prenumerera. Aktiveras via
  `scripts/setup_mqtt_auth.sh`.

## Risker i anonymt läge

| Hot | Konsekvens | Exempel |
|-----|-----------|---------|
| Sniffing | Angripare ser alla larm i klartext | `mosquitto_sub -t fallarm/events` |
| Spoofing | Angripare skickar falska larm | Se `scripts/attack_demo.sh` |
| Replay | Gammalt larm spelas upp igen | Tidigare inspelad payload |
| Obehörig enhet | Okänd enhet publicerar till topic | IP-skanning + öppen broker |

## Implementerad mitigation: autentisering

Efter körning av `scripts/setup_mqtt_auth.sh` gäller följande:

- `/etc/mosquitto/fallarm_passwd` innehåller lösenordshashar för två
  demo-roller
- `/etc/mosquitto/conf.d/fallarm-auth.conf` sätter
  `allow_anonymous false` och pekar brokern på passwd-filen
- Fog-hubben läser sina credentials från `fog/config/.env`
- Simulatorn läser sina från `fog/config/.env.sim` (alt. CLI-flaggor)
- En publicering från en klient utan credentials avvisas med
  `Connection Refused: not authorised`

### Demo-credentials

| Roll | Användarnamn | Lösenord |
|------|--------------|----------|
| Fog-hub (subscriber) | `fog-hub` | `pi-fallarm-2026` |
| Edge-enhet (publisher) | `edge-device` | `sensor-fallarm-2026` |

Dessa är **medvetet öppna demo-värden**. För produktion ska:

- `.env` och `.env.sim` vara gitignored
- Lösenord genereras starkt (t.ex. `openssl rand -base64 32`)
- Varje fysisk edge-enhet ha unika credentials så att en komprometterad
  enhet kan revokera utan att påverka övriga
- Topic-ACL:er (`/etc/mosquitto/acl.conf`) begränsa så att edge-rollen
  bara får publicera till `fallarm/events` och inte subscribe:a, medan
  fog-rollen får subscribe:a men inte publicera

## Nästa steg bortom demon

1. **TLS** — kryptera transporten med certifikat (`certfile`, `keyfile`,
   `cafile` i mosquitto.conf). Port 8883 istället för 1883.
2. **Per-enhet-certifikat** — byt lösenord mot mTLS så att varje enhet
   har ett unikt klientcertifikat signerat av en intern CA.
3. **Topic-ACL:er** — fine-grained behörigheter per roll.
4. **Rate-limiting** — begränsa antal meddelanden per tidsenhet per
   klient för att mota replay/DoS.
5. **Message signing** — signera payloads med HMAC så att även en komprometterad
   broker inte kan modifiera data mellan edge och fog.

## Referenser

- `scripts/setup_mqtt_auth.sh` — aktivera auth
- `scripts/disable_mqtt_auth.sh` — rollback till anonymt läge
- `scripts/attack_demo.sh` — visar skillnaden före/efter auth
- `config/mosquitto/fallarm-auth.conf` — drop-in-config för brokern
- `config/mosquitto/README.md` — credentials och setup-instruktioner
