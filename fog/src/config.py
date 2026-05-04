"""
Konfiguration för Fall-Larm fog-hub.

Alla värden läses från miljövariabler så att inget känsligt
committeras till git. Lägg dem i fog/config/.env på Pi:n.

Obligatoriska för produktion (med riktig C6-hårdvara):
    MQTT_PORT=8883
    MQTT_USERNAME=fog-hub
    MQTT_PASSWORD=pi-fallarm-2026
    MQTT_TLS_CA=/etc/mosquitto/certs/ca.crt
    CRYPTO_ENABLED=true
    CRYPTO_KEY_HEX=<64 hex-tecken, samma som crypto_config.h på edge>
    ALLOWED_DEVICE_IDS=esp32-c6-a1b2c3,esp32-c6-d4e5f6

För lokal demo utan TLS/kryptering räcker standardvärdena.
"""

import os
from dataclasses import dataclass, field
from typing import Optional, Set


@dataclass
class Settings:
    app_name: str

    # MQTT-anslutning
    mqtt_host: str
    mqtt_port: int
    mqtt_topic: str

    # MQTT-autentisering (username/password)
    mqtt_username: Optional[str]
    mqtt_password: Optional[str]

    # MQTT TLS — sökväg till CA-certifikat på Raspberry Pi
    # Exempel: /etc/mosquitto/certs/ca.crt
    mqtt_tls_ca: Optional[str]

    # Libsodium-kryptering
    crypto_enabled: bool
    crypto_key_hex: Optional[str]

    # Device ID-whitelist — tom mängd = tillåt alla (demo-läge)
    allowed_device_ids: Set[str]

    # Databas
    db_path: str


def get_settings() -> Settings:
    crypto_enabled = os.getenv("CRYPTO_ENABLED", "false").lower() in ("true", "1", "yes")
    crypto_key_hex = os.getenv("CRYPTO_KEY_HEX") or None

    if crypto_enabled and not crypto_key_hex:
        raise ValueError(
            "CRYPTO_ENABLED=true kräver att CRYPTO_KEY_HEX är satt "
            "(64 hex-tecken, samma nyckel som crypto_config.h på edge)"
        )

    # Kommaseparerad lista → mängd. Tomma strängar filtreras bort.
    raw_ids = os.getenv("ALLOWED_DEVICE_IDS", "")
    allowed_device_ids: Set[str] = {
        device_id.strip()
        for device_id in raw_ids.split(",")
        if device_id.strip()
    }

    return Settings(
        app_name=os.getenv("APP_NAME", "fallarm-fog-hub"),
        mqtt_host=os.getenv("MQTT_HOST", "127.0.0.1"),
        mqtt_port=int(os.getenv("MQTT_PORT", "1883")),
        mqtt_topic=os.getenv("MQTT_TOPIC", "fallarm/events"),
        mqtt_username=os.getenv("MQTT_USERNAME") or None,
        mqtt_password=os.getenv("MQTT_PASSWORD") or None,
        mqtt_tls_ca=os.getenv("MQTT_TLS_CA") or None,
        crypto_enabled=crypto_enabled,
        crypto_key_hex=crypto_key_hex,
        allowed_device_ids=allowed_device_ids,
        db_path=os.getenv("DB_PATH", "database/fall_larm_demo.db"),
    )
