# Mosquitto-konfiguration för Fall-Larm

## Filer

- `fallarm-auth.conf` — drop-in-config som aktiverar lösenordsbaserad autentisering. Kopieras till `/etc/mosquitto/conf.d/fallarm-auth.conf` av `scripts/setup_mqtt_auth.sh`.

## Demo-credentials (öppna)

| Roll | Användarnamn | Lösenord |
|------|--------------|----------|
| Fog-hub (subscriber) | `fog-hub` | `pi-fallarm-2026` |
| Edge-enhet (publisher) | `edge-device` | `sensor-fallarm-2026` |

Dessa är **inte riktiga** produktionslösenord — de är avsiktligt öppna för att kunna visas under demopresentation. I produktion ska de bytas ut, `.env`-filerna ska vara gitignored, och ACL:er ska begränsa topic-behörigheter per roll.

## Aktivera auth

```bash
sudo bash scripts/setup_mqtt_auth.sh
sudo systemctl restart fallarm-fog.service
```

## Rulla tillbaka

```bash
sudo bash scripts/disable_mqtt_auth.sh
sudo systemctl restart fallarm-fog.service
```
