"""
Konfiguration för Fall-Larm fog-hub.

Alla värden läses från miljövariabler — lägg dem i fog/config/.env på Pi:n.
load_dotenv() läser filen automatiskt vid start (se main.py).

Viktiga variabler för produktion med C6:
    MQTT_PORT=8883
    MQTT_USERNAME=fog-hub
    MQTT_PASSWORD=pi-fallarm-2026
    MQTT_TLS_CAFILE=/etc/mosquitto/certs/ca.crt
    FALLARM_CRYPTO_KEY=<64 hex-tecken, samma som crypto_config.h på edge>
    ALLOWED_DEVICE_IDS=esp32-c6-a1b2c3,esp32-c6-d4e5f6
"""

import os
from dataclasses import dataclass
from typing import Optional, Set


@dataclass
class Settings:
    app_name: str

    # MQTT-anslutning
    mqtt_host: str
    mqtt_port: int
    mqtt_topic: str
    mqtt_username: Optional[str]
    mqtt_password: Optional[str]

    # Databas
    db_path: str

    # Fas B-1: Libsodium secretbox-nyckel (32 bytes = 64 hex-tecken).
    # Ej satt = klartext-läge (demo/felsökning).
    crypto_key_hex: Optional[str]

    # Fas B-2: Device ID-whitelist — tom mängd = tillåt alla (demo-läge)
    allowed_device_ids: Set[str]

    # Fas B-3: SQLCipher-nyckel (32 bytes = 64 hex-tecken).
    db_cipher_key: Optional[str]
    # Fas B-3: Mapp för dagliga DB-säkerhetskopior.
    backup_dir: str
    # Fas B-3: Antal dagar larm bevaras (GDPR art. 9 — standard 90 dagar).
    retention_days: int

    # Fas C-1: TLS — sökväg till CA-certifikat.
    mqtt_tls_cafile: Optional[str]
    # Fas C-3: mTLS — klientcertifikat och nyckel för fog-hubben.
    mqtt_tls_certfile: Optional[str]
    mqtt_tls_keyfile: Optional[str]


def load_dotenv(path: str) -> None:
    """Läser in en enkel KEY=VALUE-fil som miljövariabler (utan extern dependency)."""
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            os.environ.setdefault(key, value)


def get_settings() -> Settings:
    # Kommaseparerad lista → mängd. Tom = tillåt alla (demo-läge).
    raw_ids = os.getenv("ALLOWED_DEVICE_IDS", "")
    allowed_device_ids: Set[str] = {
        d.strip() for d in raw_ids.split(",") if d.strip()
    }

    return Settings(
        app_name=os.getenv("APP_NAME", "fallarm-fog-hub"),
        mqtt_host=os.getenv("MQTT_HOST", "127.0.0.1"),
        mqtt_port=int(os.getenv("MQTT_PORT", "1883")),
        mqtt_topic=os.getenv("MQTT_TOPIC", "fallarm/events"),
        mqtt_username=os.getenv("MQTT_USERNAME") or None,
        mqtt_password=os.getenv("MQTT_PASSWORD") or None,
        db_path=os.getenv("DB_PATH", "database/fall_larm_demo.db"),
        crypto_key_hex=os.getenv("FALLARM_CRYPTO_KEY") or None,
        allowed_device_ids=allowed_device_ids,
        db_cipher_key=os.getenv("FALLARM_DB_KEY") or None,
        backup_dir=os.getenv("BACKUP_DIR", "database/backups"),
        retention_days=int(os.getenv("RETENTION_DAYS", "90")),
        mqtt_tls_cafile=os.getenv("MQTT_TLS_CAFILE") or None,
        mqtt_tls_certfile=os.getenv("MQTT_TLS_CERTFILE") or None,
        mqtt_tls_keyfile=os.getenv("MQTT_TLS_KEYFILE") or None,
    )
