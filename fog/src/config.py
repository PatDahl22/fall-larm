import os
from dataclasses import dataclass
from typing import Optional


@dataclass
class Settings:
    app_name: str
    mqtt_host: str
    mqtt_port: int
    mqtt_topic: str
    mqtt_username: Optional[str]
    mqtt_password: Optional[str]
    db_path: str
    # Fas B-1: Libsodium secretbox-nyckel (32 bytes som hex-sträng = 64 tecken).
    # När satt, dekrypteras MQTT-payloads innan JSON-parsing. Ej satt = klartext-läge
    # (för felsökning eller bakåtkompatibilitet med icke-krypterade publishers).
    crypto_key_hex: Optional[str]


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
    username = os.getenv("MQTT_USERNAME") or None
    password = os.getenv("MQTT_PASSWORD") or None
    crypto_key_hex = os.getenv("FALLARM_CRYPTO_KEY") or None
    return Settings(
        app_name=os.getenv("APP_NAME", "fallarm-fog-hub"),
        mqtt_host=os.getenv("MQTT_HOST", "127.0.0.1"),
        mqtt_port=int(os.getenv("MQTT_PORT", "1883")),
        mqtt_topic=os.getenv("MQTT_TOPIC", "fallarm/events"),
        mqtt_username=username,
        mqtt_password=password,
        db_path=os.getenv("DB_PATH", "database/fall_larm_demo.db"),
        crypto_key_hex=crypto_key_hex,
    )
